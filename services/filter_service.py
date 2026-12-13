"""
Filter service — applies configurable post-extraction filters to job records.

Filtering happens *after* extraction and *before* deduplication so that
duplicates created by overlapping filters are caught.

All filters are additive (AND logic): a record must pass every active filter
to be retained.  An empty filter list means "accept everything".
"""

from __future__ import annotations

import logging
from typing import Optional

from models.job import NormalisedJobRecord
from config.settings import AppConfig

logger = logging.getLogger(__name__)


class FilterService:
    """
    Apply configured filters to a list of NormalisedJobRecord objects.

    Parameters
    ----------
    config:
        The validated AppConfig.  Filters read from the config are:
        - ``experience_levels``  — allowed experience level strings
        - ``job_types``          — allowed job type strings
        - ``work_modes``         — allowed work mode strings
        - ``date_posted``        — handled upstream (JobSpy ``hours_old``);
                                   but can be re-applied here as a safety net
    """

    def __init__(self, config: AppConfig) -> None:
        self._config = config

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def apply(
        self, records: list[NormalisedJobRecord]
    ) -> tuple[list[NormalisedJobRecord], list[NormalisedJobRecord]]:
        """
        Partition *records* into (kept, discarded) based on active filters.

        Returns
        -------
        tuple[list[NormalisedJobRecord], list[NormalisedJobRecord]]
            - Records that passed all active filters.
            - Records that were discarded by at least one filter.
        """
        kept: list[NormalisedJobRecord] = []
        discarded: list[NormalisedJobRecord] = []

        active = self._active_filters()
        if not active:
            logger.info("No post-extraction filters configured — keeping all %d records.", len(records))
            return list(records), []

        logger.info(
            "Applying %d active filter(s) to %d records.", len(active), len(records)
        )

        for record in records:
            if self._passes_all(record):
                kept.append(record)
            else:
                discarded.append(record)

        logger.info(
            "Filter result: %d kept, %d discarded.", len(kept), len(discarded)
        )
        return kept, discarded

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _active_filters(self) -> list[str]:
        """Return names of filters that have at least one value configured."""
        active = []
        if self._config.experience_levels:
            active.append("experience_level")
        if self._config.job_types:
            active.append("job_type")
        if self._config.work_modes:
            active.append("work_mode")
        return active

    def _passes_all(self, record: NormalisedJobRecord) -> bool:
        """Return True if the record passes every active filter."""
        if self._config.experience_levels:
            if not self._field_matches(
                record.experience_level, self._config.experience_levels
            ):
                return False

        if self._config.job_types:
            if not self._field_matches(record.job_type, self._config.job_types):
                return False

        if self._config.work_modes:
            if not self._field_matches(record.work_mode, self._config.work_modes):
                return False

        return True

    @staticmethod
    def _field_matches(value: Optional[str], allowed: list[str]) -> bool:
        """
        Return True if *value* matches any entry in *allowed*, or if *value*
        is None/empty (we do not discard records with missing filter fields —
        absence of data is not the same as a mismatch).

        Matching is bidirectional substring after stripping hyphens and
        underscores so that e.g. ``fulltime`` matches ``full-time`` and
        ``full_time``.
        """
        if not value:
            # Field not populated — keep the record (do not silently discard
            # jobs just because Indeed didn't publish that attribute)
            return True

        def _normalise(s: str) -> str:
            return s.lower().replace("-", "").replace("_", "").replace(" ", "")

        norm_value = _normalise(value)
        for allowed_val in allowed:
            norm_allowed = _normalise(allowed_val)
            # Match if either string contains the other (handles abbreviations
            # like 'full' matching 'fulltime', and 'fulltime' matching 'full-time')
            if norm_allowed in norm_value or norm_value in norm_allowed:
                return True
        return False
