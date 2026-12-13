"""
Email alert provider — imports job listings from exported Indeed (or other)
job alert emails.

Current status: STUB — requires email integration setup
==========================================================
This provider does NOT:
  - Connect to any email server automatically.
  - Store or transmit email credentials.
  - Scrape Indeed job pages via email links.

It DOES:
  - Parse a user-supplied plain-text or JSON export of job alert emails.
  - Extract job title, company, location and URL from the structured text.
  - Normalise extracted fields into the standard job model.

To use this provider:
  1. Export your Indeed job alert emails as plain text (.txt) or use the
     JSON export format described in docs/CONFIGURATION_GUIDE.md.
  2. Set ``EMAIL_ALERTS_ENABLED=true`` in ``.env``.
  3. Set ``EMAIL_ALERTS_PATH=/path/to/your/export.txt`` or ``.json``.
  4. Run the application normally.

For a richer email integration (e.g. reading directly from Gmail/Outlook):
  - Use an OAuth-authenticated library such as ``google-auth`` or
    ``O365``, configure the credentials separately, and implement the
    ``_fetch_emails`` method below.
  - Never hardcode email passwords or tokens in source code.

Supported text export format (plain text, one job per block):
  Job Title: Python Developer
  Company: Acme Corp
  Location: Bangalore, India
  Link: https://in.indeed.com/viewjob?jk=...
  ---

Supported JSON export format:
  [
    {
      "title": "Python Developer",
      "company": "Acme Corp",
      "location": "Bangalore",
      "url": "https://in.indeed.com/viewjob?jk=...",
      "date_posted": "2024-01-10"
    }
  ]
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from models.job import JobRecord, NormalisedJobRecord, ApplicationStatus
from .base_provider import BaseJobProvider, ProviderResult, ProviderStatus
from .manual_import_provider import ManualImportProvider  # reuse field mapping

logger = logging.getLogger(__name__)

_EMAIL_ALERTS_PATH_ENV = "EMAIL_ALERTS_PATH"


class EmailAlertProvider(BaseJobProvider):
    """
    Import job listings from exported job-alert emails.

    Parameters
    ----------
    alerts_path:
        Path to the exported email file (.txt or .json).
        When ``None``, every ``search_title`` call returns ``IMPORT_MISSING``.
    """

    def __init__(self, alerts_path: Optional[Path] = None) -> None:
        self._alerts_path = alerts_path
        self._records_cache: Optional[list[NormalisedJobRecord]] = None
        self._load_error: Optional[str] = None
        self._loaded: bool = False

    @property
    def name(self) -> str:
        return "email_alerts"

    @property
    def is_available(self) -> bool:
        return True  # Structurally always available; path absence is a soft error

    def search_title(self, title: str, config) -> ProviderResult:
        if self._alerts_path is None:
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.IMPORT_MISSING,
                error_detail=(
                    "No EMAIL_ALERTS_PATH configured. "
                    "Export your job alert emails and set the path in .env."
                ),
            )

        if not self._loaded:
            self._load_file()

        if self._load_error:
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.FAILED,
                error_detail=self._load_error,
            )

        all_records = self._records_cache or []
        matched = ManualImportProvider._filter_by_title(all_records, title)

        if matched:
            for rec in matched:
                if not rec.search_keyword:
                    rec.search_keyword = title
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.IMPORT_SUCCESS,
                records=matched,
            )
        return ProviderResult(
            provider_name=self.name,
            search_title=title,
            status=ProviderStatus.IMPORT_EMPTY,
        )

    # ------------------------------------------------------------------
    # File loading
    # ------------------------------------------------------------------

    def _load_file(self) -> None:
        self._loaded = True
        path = Path(self._alerts_path)

        if not path.exists():
            self._load_error = (
                f"Email alerts file not found: {path}. "
                "Export your job alert emails and update EMAIL_ALERTS_PATH."
            )
            logger.error(self._load_error)
            return

        suffix = path.suffix.lower()
        try:
            if suffix == ".json":
                raw_records = self._parse_json(path)
            elif suffix in {".txt", ".text"}:
                raw_records = self._parse_text(path)
            else:
                self._load_error = (
                    f"Unsupported email export format '{suffix}'. Use .txt or .json."
                )
                logger.error(self._load_error)
                return
        except Exception as exc:
            self._load_error = f"Failed to parse email export {path}: {exc}"
            logger.error(self._load_error, exc_info=True)
            return

        logger.info(
            "[email_alerts] Loaded %d raw record(s) from %s", len(raw_records), path
        )
        normalised, errors = self._normalise(raw_records, path)
        self._records_cache = normalised
        if errors:
            for err in errors:
                logger.warning("[email_alerts] Row %s: %s", err.get("row"), err.get("error"))
        logger.info("[email_alerts] %d record(s) ready.", len(normalised))

    @staticmethod
    def _parse_json(path: Path) -> list[dict]:
        with path.open(encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in ("jobs", "alerts", "data", "results"):
                if key in data and isinstance(data[key], list):
                    return data[key]
        return [data] if isinstance(data, dict) else []

    @staticmethod
    def _parse_text(path: Path) -> list[dict]:
        """
        Parse a plain-text job alert export.

        Expected format (blocks separated by "---"):
            Job Title: <title>
            Company: <company>
            Location: <location>
            Link: <url>
            Date: <date>
        """
        content = path.read_text(encoding="utf-8")
        blocks = re.split(r"\n\s*---+\s*\n", content)
        records = []
        for block in blocks:
            block = block.strip()
            if not block:
                continue
            rec = {}
            for line in block.splitlines():
                if ":" not in line:
                    continue
                key, _, value = line.partition(":")
                key = key.strip().lower().replace(" ", "_")
                value = value.strip()
                if key in {"job_title", "title", "position"}:
                    rec["title"] = value
                elif key in {"company", "employer"}:
                    rec["company"] = value
                elif key in {"location", "city"}:
                    rec["location"] = value
                elif key in {"link", "url", "apply_link", "job_url"}:
                    rec["job_url"] = value
                elif key in {"date", "date_posted", "posted"}:
                    rec["date_posted"] = value
                elif key in {"description", "summary"}:
                    rec["description"] = value
            if rec:
                records.append(rec)
        return records

    def _normalise(
        self, raw_records: list[dict], source_path: Path
    ) -> tuple[list[NormalisedJobRecord], list[dict]]:
        records: list[NormalisedJobRecord] = []
        errors: list[dict] = []
        date_found = datetime.now()
        source_tag = f"email_alerts:{source_path.name}"

        for idx, raw in enumerate(raw_records):
            try:
                mapped = ManualImportProvider._map_fields(raw)
                # Ensure source tag
                if "source" not in mapped:
                    mapped["source"] = source_tag
                job = ManualImportProvider._dict_to_job_record(
                    mapped, date_found, source_path
                )
                if job is None:
                    errors.append({"row": idx, "error": "No title field"})
                    continue
                normed = NormalisedJobRecord.from_raw(job)
                records.append(normed)
            except Exception as exc:
                errors.append({"row": idx, "error": str(exc)})
        return records, errors
