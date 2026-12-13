"""
Manual import provider — imports job listings from a local CSV or JSON file.

This is the primary functional provider.  It lets users import job data they
have already gathered (e.g. from Indeed job alert emails, exported spreadsheets,
or manually curated lists) and process them through the full pipeline:
normalisation, filtering, deduplication, and HTML report generation.

Supported formats
-----------------
CSV  — standard comma-separated values; header row required.
JSON — either an array of objects, or a dict with a top-level "jobs" key.

Required fields (at least one must be present per record):
  title or job_title

All other fields are optional.  Missing fields remain as None — they are
never fabricated.

Field name mapping
------------------
The importer accepts both camelCase and snake_case column names, plus a set
of common aliases.  See ``_FIELD_MAP`` below for the full list.
"""

from __future__ import annotations

import csv
import io
import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from models.job import JobRecord, NormalisedJobRecord, ApplicationStatus
from .base_provider import BaseJobProvider, ProviderResult, ProviderStatus

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Column name aliases — maps many possible column names to canonical field names
# ---------------------------------------------------------------------------

_FIELD_MAP: dict[str, str] = {
    # Title
    "title": "title",
    "job_title": "title",
    "jobtitle": "title",
    "position": "title",
    "role": "title",
    # Company
    "company": "company",
    "company_name": "company",
    "employer": "company",
    "organisation": "company",
    "organization": "company",
    # Location
    "location": "location",
    "job_location": "location",
    "city": "location",
    "place": "location",
    # Description
    "description": "description",
    "job_description": "description",
    "summary": "description",
    "details": "description",
    # URL
    "job_url": "job_url",
    "url": "job_url",
    "link": "job_url",
    "apply_link": "job_url",
    "apply_url": "job_url",
    # Job ID
    "id": "job_id",
    "job_id": "job_id",
    "jobid": "job_id",
    # Job type
    "job_type": "job_type",
    "jobtype": "job_type",
    "employment_type": "job_type",
    "type": "job_type",
    # Work mode
    "work_mode": "work_mode",
    "workmode": "work_mode",
    "remote": "work_mode",
    "work_type": "work_mode",
    "workplace_type": "work_mode",
    # Experience
    "experience_level": "experience_level",
    "experience": "experience_level",
    "exp": "experience_level",
    "level": "experience_level",
    # Salary
    "salary": "salary_raw",
    "salary_min": "salary_min",
    "min_salary": "salary_min",
    "salary_max": "salary_max",
    "max_salary": "salary_max",
    "currency": "salary_currency",
    "salary_currency": "salary_currency",
    "salary_interval": "salary_interval",
    "interval": "salary_interval",
    # Dates
    "date_posted": "date_posted",
    "posted_date": "date_posted",
    "posted": "date_posted",
    "date": "date_posted",
    # Search keyword
    "search_keyword": "search_keyword",
    "keyword": "search_keyword",
    "search_term": "search_keyword",
    # Source
    "source": "source",
    "board": "source",
    "platform": "source",
}


class ManualImportProvider(BaseJobProvider):
    """
    Import job listings from a local CSV or JSON file.

    Parameters
    ----------
    import_path:
        Path to the CSV or JSON file to import.  When ``None``, every
        ``search_title`` call returns ``IMPORT_MISSING``.
    """

    def __init__(self, import_path: Optional[Path] = None) -> None:
        self._import_path = import_path
        self._records_cache: Optional[list[NormalisedJobRecord]] = None
        self._load_error: Optional[str] = None
        self._loaded: bool = False

    # ------------------------------------------------------------------
    # BaseJobProvider interface
    # ------------------------------------------------------------------

    @property
    def name(self) -> str:
        return "manual_import"

    @property
    def is_available(self) -> bool:
        return True  # Always structurally available; file absence is a soft error

    def search_title(self, title: str, config) -> ProviderResult:
        """
        Return records from the import file that match ``title``.

        Matching is case-insensitive substring: a record whose ``title``
        field contains the search title (or whose search_keyword equals it)
        is considered a match.  If the import file has no title column,
        all records are returned for every search title (the user populated
        the file intentionally).
        """
        if self._import_path is None:
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.IMPORT_MISSING,
                error_detail="No MANUAL_IMPORT_PATH configured in .env.",
            )

        # Load lazily — only once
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
        matched = self._filter_by_title(all_records, title)

        if matched:
            # Tag with this search keyword
            for rec in matched:
                if not rec.search_keyword:
                    rec.search_keyword = title
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.IMPORT_SUCCESS,
                records=matched,
            )
        else:
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.IMPORT_EMPTY,
            )

    # ------------------------------------------------------------------
    # File loading
    # ------------------------------------------------------------------

    def _load_file(self) -> None:
        """Load and parse the import file into ``_records_cache``."""
        self._loaded = True
        path = Path(self._import_path)

        if not path.exists():
            self._load_error = (
                f"Import file not found: {path}. "
                "Create the file or update MANUAL_IMPORT_PATH in .env."
            )
            logger.error(self._load_error)
            return

        suffix = path.suffix.lower()
        try:
            if suffix == ".csv":
                raw_records = self._parse_csv(path)
            elif suffix == ".json":
                raw_records = self._parse_json(path)
            else:
                self._load_error = (
                    f"Unsupported file format '{suffix}'. "
                    "Use .csv or .json."
                )
                logger.error(self._load_error)
                return
        except Exception as exc:
            self._load_error = f"Failed to parse {path}: {exc}"
            logger.error(self._load_error, exc_info=True)
            return

        logger.info(
            "[manual_import] Loaded %d raw record(s) from %s", len(raw_records), path
        )

        normalised, errors = self._normalise_records(raw_records, path)
        self._records_cache = normalised

        if errors:
            logger.warning(
                "[manual_import] %d record(s) failed normalisation:", len(errors)
            )
            for err in errors:
                logger.warning("  Row %s: %s", err.get("row"), err.get("error"))

        logger.info(
            "[manual_import] %d record(s) ready after normalisation.", len(normalised)
        )

    @staticmethod
    def _parse_csv(path: Path) -> list[dict]:
        """Parse a CSV file into a list of raw dicts."""
        rows = []
        with path.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                rows.append(dict(row))
        return rows

    @staticmethod
    def _parse_json(path: Path) -> list[dict]:
        """Parse a JSON file into a list of raw dicts."""
        with path.open(encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            # Accept {"jobs": [...]} or {"data": [...]} or {"results": [...]}
            for key in ("jobs", "data", "results", "listings"):
                if key in data and isinstance(data[key], list):
                    return data[key]
            # Single-object dict — wrap in a list
            return [data]
        raise ValueError(
            "JSON file must contain an array or an object with a 'jobs' key."
        )

    # ------------------------------------------------------------------
    # Normalisation
    # ------------------------------------------------------------------

    def _normalise_records(
        self, raw_records: list[dict], source_path: Path
    ) -> tuple[list[NormalisedJobRecord], list[dict]]:
        """Convert raw dicts to NormalisedJobRecord objects."""
        records: list[NormalisedJobRecord] = []
        errors: list[dict] = []
        date_found = datetime.now()

        for idx, raw in enumerate(raw_records):
            try:
                mapped = self._map_fields(raw)
                record = self._dict_to_job_record(mapped, date_found, source_path)
                if record is None:
                    logger.warning(
                        "[manual_import] Row %d has no title — skipping.", idx
                    )
                    errors.append({"row": idx, "error": "No title field found"})
                    continue
                normed = NormalisedJobRecord.from_raw(record)
                records.append(normed)
            except Exception as exc:
                logger.error(
                    "[manual_import] Row %d normalisation failed: %s", idx, exc
                )
                errors.append({"row": idx, "error": str(exc)})

        return records, errors

    @staticmethod
    def _map_fields(raw: dict) -> dict:
        """
        Remap raw column names to canonical field names using ``_FIELD_MAP``.

        Unknown column names are retained under their original name in case
        the caller wants to inspect them, but are not passed to the model.
        """
        mapped: dict = {}
        for key, value in raw.items():
            canonical = _FIELD_MAP.get(key.lower().strip().replace(" ", "_"))
            if canonical:
                # First writer wins — do not overwrite an earlier mapping
                if canonical not in mapped:
                    mapped[canonical] = value
        return mapped

    @staticmethod
    def _coerce_date(value) -> Optional[date]:
        if not value or (isinstance(value, str) and not value.strip()):
            return None
        if isinstance(value, date):
            return value
        if isinstance(value, datetime):
            return value.date()
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(str(value).strip(), fmt).date()
            except ValueError:
                continue
        return None

    @staticmethod
    def _coerce_float(value) -> Optional[float]:
        if value is None or value == "":
            return None
        try:
            return float(str(value).replace(",", "").strip())
        except (ValueError, TypeError):
            return None

    @classmethod
    def _dict_to_job_record(
        cls, mapped: dict, date_found: datetime, source_path: Path
    ) -> Optional[JobRecord]:
        """Convert a mapped dict to a JobRecord, or None if no title."""
        title = (mapped.get("title") or "").strip() or None
        if not title:
            return None

        # Handle "salary" as a raw string when min/max not separately provided
        salary_raw = mapped.get("salary_raw", "")
        salary_min = cls._coerce_float(mapped.get("salary_min"))
        salary_max = cls._coerce_float(mapped.get("salary_max"))

        # If only a raw salary string is present, store it in description context
        # We do not parse freeform salary strings to avoid fabrication
        description = (mapped.get("description") or "").strip() or None
        if salary_raw and salary_min is None and salary_max is None:
            salary_note = f"Salary: {salary_raw}"
            description = (description + "\n" + salary_note).strip() if description else salary_note

        source = (mapped.get("source") or "").strip() or f"manual_import:{source_path.name}"

        return JobRecord(
            job_id=(mapped.get("job_id") or "").strip() or None,
            job_url=(mapped.get("job_url") or "").strip() or None,
            title=title,
            company=(mapped.get("company") or "").strip() or None,
            location=(mapped.get("location") or "").strip() or None,
            description=description,
            salary_min=salary_min,
            salary_max=salary_max,
            salary_currency=(mapped.get("salary_currency") or "").strip() or None,
            salary_interval=(mapped.get("salary_interval") or "").strip() or None,
            job_type=(mapped.get("job_type") or "").strip() or None,
            work_mode=(mapped.get("work_mode") or "").strip() or None,
            experience_level=(mapped.get("experience_level") or "").strip() or None,
            date_posted=cls._coerce_date(mapped.get("date_posted")),
            date_found=date_found,
            search_keyword=(mapped.get("search_keyword") or "").strip() or None,
            source=source,
            application_status=ApplicationStatus.NOT_APPLIED,
        )

    # ------------------------------------------------------------------
    # Title matching
    # ------------------------------------------------------------------

    @staticmethod
    def _filter_by_title(
        records: list[NormalisedJobRecord], title: str
    ) -> list[NormalisedJobRecord]:
        """
        Return records that match the search title.

        A record matches if:
        - Its ``title`` field contains the search title (case-insensitive).
        - Or its ``search_keyword`` equals the search title (case-insensitive).
        - Or it has no title field set (return everything).

        Records are returned as fresh copies to avoid mutating the cache.
        """
        import copy
        title_lower = title.lower()
        matched = []
        for rec in records:
            rec_title = (rec.title or "").lower()
            rec_keyword = (rec.search_keyword or "").lower()
            # If record has no title at all, include it for every search title
            if not rec_title:
                matched.append(copy.copy(rec))
                continue
            if title_lower in rec_title or rec_title in title_lower:
                matched.append(copy.copy(rec))
                continue
            if rec_keyword == title_lower:
                matched.append(copy.copy(rec))
                continue
        return matched
