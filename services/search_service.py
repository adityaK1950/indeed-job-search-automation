"""
Search service — provider-based job search orchestrator.

This module replaces the previous python-jobspy / Indeed scraping
implementation with a modular provider architecture.

Architecture
------------
The ``SearchService`` holds a list of ``BaseJobProvider`` instances.
For each job title it asks every enabled provider to search, collects the
``ProviderResult`` objects, and returns a combined list of records plus a
per-provider status summary.

Adding a new authorised provider
---------------------------------
1. Create a class in ``services/providers/`` that inherits ``BaseJobProvider``.
2. Add a toggle to ``AppConfig`` (e.g. ``my_board_enabled``).
3. Register it in ``SearchService._build_providers()`` below.
4. Document it in ``docs/HOW_IT_WORKS.md``.

No changes to extraction, filtering, deduplication or reporting are needed.

Compliance notice
-----------------
Indeed's Terms of Service prohibit automated scraping without written
permission.  ``python-jobspy`` has been removed from this codebase.
The ``IndeedProvider`` stub returns NOT_AUTHORIZED until a written
agreement and authorised API credentials are in place.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from config.settings import AppConfig
from models.job import NormalisedJobRecord
from services.providers.base_provider import (
    BaseJobProvider,
    ProviderResult,
    ProviderStatus,
)
from services.providers.indeed_provider import IndeedProvider
from services.providers.manual_import_provider import ManualImportProvider
from services.providers.email_alert_provider import EmailAlertProvider

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Per-provider run summary
# ---------------------------------------------------------------------------


@dataclass
class ProviderSummary:
    """
    Aggregated outcome for one provider across all searched titles.

    This is what the HTML report displays in its provider-status section.
    """
    provider_name: str
    enabled: bool
    titles_searched: int = 0
    titles_succeeded: int = 0
    titles_empty: int = 0
    titles_failed: int = 0
    titles_not_authorized: int = 0
    titles_unavailable: int = 0
    titles_blocked: int = 0
    total_records: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def overall_status(self) -> str:
        """Human-readable single-line status for display."""
        if not self.enabled:
            return "Disabled"
        if self.titles_not_authorized > 0 and self.titles_succeeded == 0:
            return "Not authorised — no results"
        if self.titles_succeeded > 0:
            if self.titles_failed or self.titles_unavailable:
                return (
                    f"Partial — {self.total_records} record(s); "
                    f"{self.titles_failed + self.titles_unavailable} "
                    "title(s) stopped or failed"
                )
            return f"OK — {self.total_records} record(s)"
        if self.titles_unavailable or self.titles_blocked:
            return "Unavailable — no results"
        if self.titles_failed > 0:
            return f"Errors on {self.titles_failed} title(s)"
        return "No results"


# ---------------------------------------------------------------------------
# Search service
# ---------------------------------------------------------------------------


class SearchService:
    """
    Orchestrates all enabled job-search providers.

    Parameters
    ----------
    config:
        Validated AppConfig instance.
    """

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._providers: list[BaseJobProvider] = self._build_providers()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def search_all_titles(
        self,
        titles: list[str],
    ) -> tuple[list[NormalisedJobRecord], list[ProviderSummary]]:
        """
        Run all enabled providers against every title in ``titles``.

        Parameters
        ----------
        titles:
            List of job title strings to search.

        Returns
        -------
        tuple[list[NormalisedJobRecord], list[ProviderSummary]]
            - Combined list of all job records from all providers.
            - Per-provider summary objects (for the HTML report status section).
        """
        if not self._providers:
            logger.warning(
                "No providers are enabled. "
                "Set MANUAL_IMPORT_ENABLED=true and MANUAL_IMPORT_PATH=... "
                "in your .env, or enable another authorised provider."
            )

        all_records: list[NormalisedJobRecord] = []
        summaries: list[ProviderSummary] = []

        for provider in self._providers:
            summary = self._run_provider(provider, titles)
            summaries.append(summary)
            # Collect all records from this provider
            # (we do not deduplicate here — that is DeduplicationService's job)

        # Gather records from individual title results stored in summaries
        # We need to re-collect them from the per-title results
        all_records = self._collect_records(titles)

        return all_records, summaries

    # ------------------------------------------------------------------
    # Provider execution
    # ------------------------------------------------------------------

    def _run_provider(
        self, provider: BaseJobProvider, titles: list[str]
    ) -> ProviderSummary:
        """Execute one provider against all titles; return its summary."""
        cfg = self._config
        summary = ProviderSummary(
            provider_name=provider.name,
            enabled=provider.is_available,
        )

        logger.info(
            "Provider [%s] — searching %d title(s).", provider.name, len(titles)
        )

        for title in titles:
            summary.titles_searched += 1

            if not provider.is_available:
                summary.titles_unavailable += 1
                continue

            try:
                result: ProviderResult = provider.search_title(title, cfg)
            except Exception as exc:
                logger.error(
                    "[%s] Unhandled error for '%s': %s",
                    provider.name, title, exc, exc_info=True,
                )
                summary.titles_failed += 1
                summary.errors.append(f"'{title}': {exc}")
                continue

            # Tally the result
            if result.status in {ProviderStatus.SUCCESS, ProviderStatus.IMPORT_SUCCESS}:
                summary.titles_succeeded += 1
                summary.total_records += result.result_count
                self._record_buffer.extend(result.records)
            elif result.status in {ProviderStatus.SUCCESS_EMPTY, ProviderStatus.IMPORT_EMPTY}:
                summary.titles_empty += 1
            elif result.status == ProviderStatus.NOT_AUTHORIZED:
                summary.titles_not_authorized += 1
                if result.error_detail:
                    summary.errors.append(result.error_detail)
                logger.warning(
                    "[%s] NOT AUTHORIZED for '%s': %s",
                    provider.name, title, result.error_detail,
                )
            elif result.status == ProviderStatus.UNAVAILABLE:
                summary.titles_unavailable += 1
            elif result.status in {ProviderStatus.IMPORT_MISSING}:
                summary.titles_unavailable += 1
                if result.error_detail:
                    summary.errors.append(result.error_detail)
                logger.info(
                    "[%s] '%s': %s", provider.name, title, result.error_detail
                )
            elif result.status == ProviderStatus.FAILED:
                summary.titles_failed += 1
                summary.errors.append(f"'{title}': {result.error_detail}")
                logger.error(
                    "[%s] FAILED for '%s': %s",
                    provider.name, title, result.error_detail,
                )

        logger.info(
            "[%s] Done — %s",
            provider.name,
            summary.overall_status,
        )
        return summary

    # ------------------------------------------------------------------
    # Provider construction
    # ------------------------------------------------------------------

    def _build_providers(self) -> list[BaseJobProvider]:
        """
        Instantiate enabled providers from the current configuration.

        Provider registration:
        - To add a new provider, instantiate it here when its toggle is True.
        - Keep providers in a sensible priority order (fastest / most reliable first).
        """
        providers: list[BaseJobProvider] = []
        cfg = self._config

        # --- Manual import (always available; default enabled) ---
        if cfg.manual_import_enabled:
            providers.append(ManualImportProvider(import_path=cfg.manual_import_path))
            logger.debug("Registered provider: manual_import")

        # --- Email alerts (enabled when configured) ---
        if cfg.email_alerts_enabled:
            alerts_path = _env_path("EMAIL_ALERTS_PATH")
            providers.append(EmailAlertProvider(alerts_path=alerts_path))
            logger.debug("Registered provider: email_alerts")

        # --- Indeed (requires written authorisation + API key) ---
        if cfg.indeed_enabled:
            providers.append(IndeedProvider())
            logger.debug("Registered provider: indeed (note: requires API key)")

        # Reset record buffer for this run
        self._record_buffer: list[NormalisedJobRecord] = []

        return providers

    def _collect_records(self, titles: list[str]) -> list[NormalisedJobRecord]:
        """Return the records accumulated in _record_buffer during this run."""
        return list(self._record_buffer)

    # ------------------------------------------------------------------
    # Convenience query
    # ------------------------------------------------------------------

    @property
    def provider_names(self) -> list[str]:
        """Names of all registered providers."""
        return [p.name for p in self._providers]


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _env_path(env_var: str) -> Optional[Path]:
    """Return a Path from an env var, or None if not set."""
    raw = os.environ.get(env_var, "").strip()
    return Path(raw) if raw else None
