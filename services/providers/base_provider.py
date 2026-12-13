"""
Base provider interface for all job-search providers.

Every provider must:
  1. Inherit ``BaseJobProvider``.
  2. Implement ``name`` (property) and ``search(title, config)`` (method).
  3. Return a ``ProviderResult`` for every title — never raise unhandled.
  4. Never fabricate job data.
  5. Never attempt access that is not explicitly authorised.

Adding a new provider
---------------------
  1. Create ``services/providers/my_provider.py``.
  2. Subclass ``BaseJobProvider``.
  3. Implement ``name`` and ``search``.
  4. Register it in ``services/providers/__init__.py``.
  5. Add an ``enabled`` toggle to ``AppConfig`` and ``SearchService``.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from models.job import NormalisedJobRecord

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Provider status
# ---------------------------------------------------------------------------


class ProviderStatus(str, Enum):
    """
    Outcome of a single provider search call.

    These values are shown verbatim in the HTML report's provider-status
    section so that users can see exactly what happened.
    """
    SUCCESS = "success"              # search completed; ≥1 results returned
    SUCCESS_EMPTY = "success_empty"  # search completed; 0 results for this title
    NOT_AUTHORIZED = "not_authorized"# provider lacks written permission / API key
    UNAVAILABLE = "unavailable"      # provider is disabled in config
    IMPORT_SUCCESS = "import_success"# file import completed successfully
    IMPORT_EMPTY = "import_empty"    # file provided but contained no matching records
    IMPORT_MISSING = "import_missing"# no import file configured or found
    FAILED = "failed"                # unexpected error during search/import


# Human-readable labels for the HTML report
PROVIDER_STATUS_LABELS: dict[ProviderStatus, str] = {
    ProviderStatus.SUCCESS:        "✅  Searched — results found",
    ProviderStatus.SUCCESS_EMPTY:  "🔍  Searched — no results for this title",
    ProviderStatus.NOT_AUTHORIZED: "🔒  Not authorised — no API key or written permission",
    ProviderStatus.UNAVAILABLE:    "⏭️   Skipped — provider disabled in config",
    ProviderStatus.IMPORT_SUCCESS: "✅  Import successful",
    ProviderStatus.IMPORT_EMPTY:   "📂  Import file found but no matching records",
    ProviderStatus.IMPORT_MISSING: "📂  No import file configured",
    ProviderStatus.FAILED:         "❌  Failed — see logs for details",
}


# ---------------------------------------------------------------------------
# Provider result
# ---------------------------------------------------------------------------


@dataclass
class ProviderResult:
    """
    The outcome of a single provider execution for one job title.

    ``records`` is an empty list whenever ``status`` is anything other than
    ``SUCCESS`` or ``IMPORT_SUCCESS``.
    ``error_detail`` carries a human-readable explanation when ``status``
    is ``FAILED`` or ``NOT_AUTHORIZED``.
    """
    provider_name: str
    search_title: str
    status: ProviderStatus
    records: list[NormalisedJobRecord] = field(default_factory=list)
    error_detail: Optional[str] = None

    @property
    def succeeded(self) -> bool:
        return self.status in {ProviderStatus.SUCCESS, ProviderStatus.IMPORT_SUCCESS}

    @property
    def result_count(self) -> int:
        return len(self.records)

    def summary_line(self) -> str:
        label = PROVIDER_STATUS_LABELS.get(self.status, self.status.value)
        base = f"[{self.provider_name}] '{self.search_title}' → {label}"
        if self.succeeded:
            base += f" ({self.result_count} record(s))"
        if self.error_detail:
            base += f" — {self.error_detail}"
        return base


# ---------------------------------------------------------------------------
# Base provider
# ---------------------------------------------------------------------------


class BaseJobProvider(ABC):
    """
    Abstract base class for job-search providers.

    Subclasses must implement:
    - ``name`` property
    - ``is_available`` property
    - ``search_title(title, config)`` method

    They must also honour:
    - Never raise an unhandled exception from ``search_title``.
    - Never fabricate job data.
    - Never access a source that is not explicitly authorised.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Short machine-readable provider identifier, e.g. 'indeed'."""

    @property
    @abstractmethod
    def is_available(self) -> bool:
        """
        True if this provider is currently operational (enabled + authorised).

        This is checked before calling ``search_title``.  When False, the
        ``SearchService`` records a ``UNAVAILABLE`` or ``NOT_AUTHORIZED``
        result without calling ``search_title`` at all.
        """

    @abstractmethod
    def search_title(
        self, title: str, config
    ) -> ProviderResult:
        """
        Search for jobs matching ``title`` and return a ``ProviderResult``.

        Parameters
        ----------
        title:
            The job title string to search, e.g. "Python Developer".
        config:
            The validated ``AppConfig`` instance.

        Returns
        -------
        ProviderResult
            Always returns a result — never raises.
        """

    def search_all_titles(
        self, titles: list[str], config
    ) -> list[ProviderResult]:
        """
        Search for all titles in ``titles``.

        Default implementation calls ``search_title`` sequentially.
        Providers with batch APIs may override this.

        Returns one ``ProviderResult`` per title.
        """
        results: list[ProviderResult] = []
        for title in titles:
            if not self.is_available:
                results.append(ProviderResult(
                    provider_name=self.name,
                    search_title=title,
                    status=ProviderStatus.UNAVAILABLE,
                ))
                continue
            try:
                result = self.search_title(title, config)
                logger.info(result.summary_line())
                results.append(result)
            except Exception as exc:
                logger.error(
                    "[%s] Unhandled error searching '%s': %s",
                    self.name, title, exc, exc_info=True,
                )
                results.append(ProviderResult(
                    provider_name=self.name,
                    search_title=title,
                    status=ProviderStatus.FAILED,
                    error_detail=str(exc),
                ))
        return results
