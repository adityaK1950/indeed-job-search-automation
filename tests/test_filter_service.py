"""
Unit tests for FilterService.

Tests verify that the filter logic correctly partitions records based on
configured experience level, job type and work mode — and that records with
missing field values are never silently discarded.
"""

from __future__ import annotations

import pytest
from datetime import datetime
from models.job import NormalisedJobRecord, JobRecord, ApplicationStatus
from services.filter_service import FilterService
from config.settings import AppConfig


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_record(**kwargs) -> NormalisedJobRecord:
    """Return a minimal NormalisedJobRecord with optional field overrides."""
    raw = JobRecord(
        job_id=kwargs.get("job_id", "test-id-1"),
        title=kwargs.get("title", "Python Developer"),
        company=kwargs.get("company", "Acme Corp"),
        location=kwargs.get("location", "Bangalore"),
        job_type=kwargs.get("job_type", None),
        work_mode=kwargs.get("work_mode", None),
        experience_level=kwargs.get("experience_level", None),
        date_found=datetime(2024, 1, 15, 10, 0, 0),
    )
    return NormalisedJobRecord.from_raw(raw)


def _make_config(**overrides) -> AppConfig:
    cfg = AppConfig()
    for k, v in overrides.items():
        setattr(cfg, k, v)
    return cfg


# ---------------------------------------------------------------------------
# Tests — no active filters
# ---------------------------------------------------------------------------

class TestNoFilters:
    def test_all_records_kept_when_no_filters(self):
        records = [_make_record(job_id=f"id-{i}") for i in range(5)]
        config = _make_config()
        kept, discarded = FilterService(config).apply(records)
        assert len(kept) == 5
        assert len(discarded) == 0

    def test_empty_input_returns_empty(self):
        config = _make_config()
        kept, discarded = FilterService(config).apply([])
        assert kept == []
        assert discarded == []


# ---------------------------------------------------------------------------
# Tests — job_type filter
# ---------------------------------------------------------------------------

class TestJobTypeFilter:
    def test_matching_job_type_is_kept(self):
        records = [_make_record(job_id="a", job_type="fulltime")]
        config = _make_config(job_types=["fulltime"])
        kept, discarded = FilterService(config).apply(records)
        assert len(kept) == 1
        assert len(discarded) == 0

    def test_non_matching_job_type_is_discarded(self):
        records = [_make_record(job_id="a", job_type="parttime")]
        config = _make_config(job_types=["fulltime"])
        kept, discarded = FilterService(config).apply(records)
        assert len(kept) == 0
        assert len(discarded) == 1

    def test_missing_job_type_is_kept(self):
        """Records without a job_type must NOT be discarded by the job_type filter."""
        records = [_make_record(job_id="a", job_type=None)]
        config = _make_config(job_types=["fulltime"])
        kept, discarded = FilterService(config).apply(records)
        assert len(kept) == 1

    def test_partial_match(self):
        """'fulltime' filter should match a record whose job_type is 'full-time'."""
        records = [_make_record(job_id="a", job_type="full-time")]
        config = _make_config(job_types=["fulltime"])
        kept, _ = FilterService(config).apply(records)
        assert len(kept) == 1

    def test_multiple_allowed_types(self):
        records = [
            _make_record(job_id="a", job_type="fulltime"),
            _make_record(job_id="b", job_type="contract"),
            _make_record(job_id="c", job_type="parttime"),
        ]
        config = _make_config(job_types=["fulltime", "contract"])
        kept, discarded = FilterService(config).apply(records)
        assert len(kept) == 2
        assert len(discarded) == 1


# ---------------------------------------------------------------------------
# Tests — work_mode filter
# ---------------------------------------------------------------------------

class TestWorkModeFilter:
    def test_remote_kept(self):
        records = [_make_record(job_id="a", work_mode="remote")]
        config = _make_config(work_modes=["remote"])
        kept, _ = FilterService(config).apply(records)
        assert len(kept) == 1

    def test_onsite_discarded_when_remote_only(self):
        records = [_make_record(job_id="a", work_mode="onsite")]
        config = _make_config(work_modes=["remote"])
        _, discarded = FilterService(config).apply(records)
        assert len(discarded) == 1

    def test_missing_work_mode_kept(self):
        records = [_make_record(job_id="a", work_mode=None)]
        config = _make_config(work_modes=["remote"])
        kept, _ = FilterService(config).apply(records)
        assert len(kept) == 1


# ---------------------------------------------------------------------------
# Tests — experience_level filter
# ---------------------------------------------------------------------------

class TestExperienceLevelFilter:
    def test_entry_level_kept(self):
        records = [_make_record(job_id="a", experience_level="entry_level")]
        config = _make_config(experience_levels=["entry_level"])
        kept, _ = FilterService(config).apply(records)
        assert len(kept) == 1

    def test_senior_discarded(self):
        records = [_make_record(job_id="a", experience_level="senior_level")]
        config = _make_config(experience_levels=["entry_level"])
        _, discarded = FilterService(config).apply(records)
        assert len(discarded) == 1


# ---------------------------------------------------------------------------
# Tests — combined filters (AND logic)
# ---------------------------------------------------------------------------

class TestCombinedFilters:
    def test_record_must_pass_all_filters(self):
        records = [
            _make_record(job_id="a", job_type="fulltime", work_mode="remote"),   # pass both
            _make_record(job_id="b", job_type="fulltime", work_mode="onsite"),   # fail work_mode
            _make_record(job_id="c", job_type="parttime", work_mode="remote"),   # fail job_type
        ]
        config = _make_config(job_types=["fulltime"], work_modes=["remote"])
        kept, discarded = FilterService(config).apply(records)
        assert len(kept) == 1
        assert kept[0].job_id == "a"
        assert len(discarded) == 2
