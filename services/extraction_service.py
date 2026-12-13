"""
Extraction service — converts raw DataFrames into JobRecord objects.

This service handles DataFrames supplied by providers that use a tabular
format (e.g. a future authorised API adapter).  Most providers return
NormalisedJobRecord objects directly; this service exists for DataFrame-
based adapters and for backwards compatibility.

If a provider returns NormalisedJobRecord objects directly (as the
ManualImportProvider and EmailAlertProvider do), ExtractionService is
not called — the records are passed straight to FilterService.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, Optional

import pandas as pd

from models.job import JobRecord, NormalisedJobRecord, ApplicationStatus

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Column name constants — standard field names used by DataFrame-based adapters
# ---------------------------------------------------------------------------

_COL_SITE = "site"
_COL_JOB_URL = "job_url"
_COL_JOB_URL_DIRECT = "job_url_direct"
_COL_TITLE = "title"
_COL_COMPANY = "company"
_COL_LOCATION = "location"
_COL_DESCRIPTION = "description"
_COL_DATE_POSTED = "date_posted"
_COL_JOB_TYPE = "job_type"
_COL_SALARY_MIN = "min_amount"
_COL_SALARY_MAX = "max_amount"
_COL_SALARY_CURRENCY = "currency"
_COL_SALARY_INTERVAL = "interval"
_COL_WORK_MODE = "is_remote"          # boolean in older versions
_COL_EXPERIENCE = "job_level"
_COL_ID = "id"
_COL_SEARCH_KEYWORD = "search_keyword"  # injected by SearchService


class ExtractionService:
    """
    Converts a list of DataFrames into NormalisedJobRecord objects.

    This service is used by DataFrame-based provider adapters (e.g. a future
    authorised API that returns tabular data).  Providers that return
    NormalisedJobRecord objects directly (ManualImportProvider,
    EmailAlertProvider) bypass this service entirely.

    Parameters
    ----------
    date_found:
        The ``datetime`` stamped onto every record as "when it was found".
        Defaults to ``datetime.now()`` at the time the service is constructed.
    """

    def __init__(self, date_found: Optional[datetime] = None) -> None:
        self._date_found = date_found or datetime.now()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def extract_all(
        self, dataframes: list[pd.DataFrame]
    ) -> tuple[list[NormalisedJobRecord], list[dict]]:
        """
        Convert a list of DataFrames into NormalisedJobRecord objects.

        Parameters
        ----------
        dataframes:
            Raw DataFrames from SearchService.search_all_titles.

        Returns
        -------
        tuple[list[NormalisedJobRecord], list[dict]]
            - Successfully extracted and normalised records.
            - List of error dicts for rows that failed extraction; each dict
              contains ``row_index``, ``search_keyword`` and ``error``.
        """
        records: list[NormalisedJobRecord] = []
        errors: list[dict] = []

        total_rows = sum(len(df) for df in dataframes)
        logger.info("Extracting %d raw rows from %d DataFrame(s).", total_rows, len(dataframes))

        for df in dataframes:
            df_records, df_errors = self._extract_dataframe(df)
            records.extend(df_records)
            errors.extend(df_errors)

        logger.info(
            "Extraction complete: %d records, %d errors.",
            len(records),
            len(errors),
        )
        if errors:
            logger.warning(
                "%d row(s) failed extraction — see logs for details.", len(errors)
            )

        return records, errors

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_dataframe(
        self, df: pd.DataFrame
    ) -> tuple[list[NormalisedJobRecord], list[dict]]:
        records: list[NormalisedJobRecord] = []
        errors: list[dict] = []

        for idx, row in df.iterrows():
            try:
                raw = self._row_to_job_record(row)
                normed = NormalisedJobRecord.from_raw(raw)
                records.append(normed)
            except Exception as exc:
                keyword = self._safe_str(row, _COL_SEARCH_KEYWORD)
                logger.error(
                    "Failed to extract row %s (keyword=%s): %s", idx, keyword, exc
                )
                errors.append(
                    {"row_index": idx, "search_keyword": keyword, "error": str(exc)}
                )

        return records, errors

    def _row_to_job_record(self, row: pd.Series) -> JobRecord:
        """Map a single DataFrame row to a JobRecord."""
        # Respect a 'source' column if the DataFrame has one; otherwise unknown
        source = self._safe_str(row, "source") or "unknown"
        return JobRecord(
            job_id=self._safe_str(row, _COL_ID),
            job_url=self._prefer_str(row, [_COL_JOB_URL, _COL_JOB_URL_DIRECT]),
            title=self._safe_str(row, _COL_TITLE),
            company=self._safe_str(row, _COL_COMPANY),
            location=self._safe_str(row, _COL_LOCATION),
            description=self._safe_str(row, _COL_DESCRIPTION),
            salary_min=self._safe_float(row, _COL_SALARY_MIN),
            salary_max=self._safe_float(row, _COL_SALARY_MAX),
            salary_currency=self._safe_str(row, _COL_SALARY_CURRENCY),
            salary_interval=self._safe_str(row, _COL_SALARY_INTERVAL),
            job_type=self._safe_str(row, _COL_JOB_TYPE),
            work_mode=self._extract_work_mode(row),
            experience_level=self._safe_str(row, _COL_EXPERIENCE),
            date_posted=self._safe_date(row, _COL_DATE_POSTED),
            date_found=self._date_found,
            search_keyword=self._safe_str(row, _COL_SEARCH_KEYWORD),
            source=source,
            application_status=ApplicationStatus.NOT_APPLIED,
        )

    # ------------------------------------------------------------------
    # Row-level field extractors
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_str(row: pd.Series, col: str) -> Optional[str]:
        """Return stripped string or None for missing/null/NaN values."""
        if col not in row.index:
            return None
        val = row[col]
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        s = str(val).strip()
        return s if s and s.lower() not in {"nan", "none", "null"} else None

    @staticmethod
    def _prefer_str(row: pd.Series, cols: list[str]) -> Optional[str]:
        """Return the first non-null string from an ordered list of columns."""
        for col in cols:
            val = ExtractionService._safe_str(row, col)
            if val:
                return val
        return None

    @staticmethod
    def _safe_float(row: pd.Series, col: str) -> Optional[float]:
        if col not in row.index:
            return None
        val = row[col]
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _safe_date(row: pd.Series, col: str) -> Optional[date]:
        if col not in row.index:
            return None
        val = row[col]
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        if isinstance(val, (date, datetime)):
            return val.date() if isinstance(val, datetime) else val
        try:
            return pd.to_datetime(val).date()
        except Exception:
            return None

    @staticmethod
    def _extract_work_mode(row: pd.Series) -> Optional[str]:
        """
        Derive a human-readable work mode string from a DataFrame row.

        Handles both a boolean ``is_remote`` column and string work-mode
        columns from various adapter schemas.
        """
        # Boolean is_remote column
        if _COL_WORK_MODE in row.index:
            val = row[_COL_WORK_MODE]
            if isinstance(val, bool):
                return "remote" if val else None
            if isinstance(val, str) and val.strip().lower() not in {"nan", "none", ""}:
                return val.strip().lower()

        # Alternative string columns from other adapters
        for alt_col in ("work_type", "remote_work_type", "job_work_model"):
            if alt_col in row.index:
                val = ExtractionService._safe_str(row, alt_col)
                if val:
                    return val.lower()

        return None
