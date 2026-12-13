"""
Unit tests for the provider base interface.

Verifies ProviderResult behaviour, ProviderStatus semantics and that
BaseJobProvider.search_all_titles correctly handles unavailable providers
and catches unhandled exceptions without crashing.
"""

from __future__ import annotations

import pytest

from services.providers.base_provider import (
    BaseJobProvider,
    ProviderResult,
    ProviderStatus,
    PROVIDER_STATUS_LABELS,
)
from models.job import NormalisedJobRecord, JobRecord
from config.settings import AppConfig


# ---------------------------------------------------------------------------
# Minimal concrete provider for testing
# ---------------------------------------------------------------------------

class _AlwaysSucceedProvider(BaseJobProvider):
    def __init__(self, records_per_title: int = 1):
        self._n = records_per_title

    @property
    def name(self) -> str:
        return "test_succeed"

    @property
    def is_available(self) -> bool:
        return True

    def search_title(self, title, config) -> ProviderResult:
        records = []
        for i in range(self._n):
            raw = JobRecord(job_id=f"id-{title}-{i}", title=title, company=f"Co {i}")
            records.append(NormalisedJobRecord.from_raw(raw))
        return ProviderResult(
            provider_name=self.name,
            search_title=title,
            status=ProviderStatus.SUCCESS,
            records=records,
        )


class _AlwaysFailProvider(BaseJobProvider):
    @property
    def name(self) -> str:
        return "test_fail"

    @property
    def is_available(self) -> bool:
        return True

    def search_title(self, title, config) -> ProviderResult:
        raise RuntimeError("Simulated provider crash")


class _UnavailableProvider(BaseJobProvider):
    @property
    def name(self) -> str:
        return "test_unavailable"

    @property
    def is_available(self) -> bool:
        return False

    def search_title(self, title, config) -> ProviderResult:
        raise AssertionError("search_title should not be called when unavailable")


# ---------------------------------------------------------------------------
# ProviderResult tests
# ---------------------------------------------------------------------------

class TestProviderResult:
    def test_succeeded_true_on_success(self):
        r = ProviderResult("p", "title", ProviderStatus.SUCCESS)
        assert r.succeeded is True

    def test_succeeded_true_on_import_success(self):
        r = ProviderResult("p", "title", ProviderStatus.IMPORT_SUCCESS)
        assert r.succeeded is True

    def test_succeeded_false_on_not_authorized(self):
        r = ProviderResult("p", "title", ProviderStatus.NOT_AUTHORIZED)
        assert r.succeeded is False

    def test_result_count_zero_by_default(self):
        r = ProviderResult("p", "title", ProviderStatus.SUCCESS)
        assert r.result_count == 0

    def test_result_count_reflects_records(self):
        raw = JobRecord(title="Dev", company="X")
        rec = NormalisedJobRecord.from_raw(raw)
        r = ProviderResult("p", "title", ProviderStatus.SUCCESS, records=[rec])
        assert r.result_count == 1

    def test_summary_line_includes_provider_name(self):
        r = ProviderResult("indeed", "Python Developer", ProviderStatus.NOT_AUTHORIZED,
                           error_detail="No API key")
        line = r.summary_line()
        assert "indeed" in line
        assert "Python Developer" in line

    def test_summary_line_includes_count_on_success(self):
        raw = JobRecord(title="Dev", company="X")
        rec = NormalisedJobRecord.from_raw(raw)
        r = ProviderResult("p", "t", ProviderStatus.SUCCESS, records=[rec])
        assert "1" in r.summary_line()


# ---------------------------------------------------------------------------
# ProviderStatus labels
# ---------------------------------------------------------------------------

class TestProviderStatusLabels:
    def test_all_statuses_have_labels(self):
        for status in ProviderStatus:
            assert status in PROVIDER_STATUS_LABELS, (
                f"ProviderStatus.{status.name} has no entry in PROVIDER_STATUS_LABELS"
            )

    def test_labels_are_non_empty_strings(self):
        for status, label in PROVIDER_STATUS_LABELS.items():
            assert isinstance(label, str)
            assert len(label.strip()) > 0


# ---------------------------------------------------------------------------
# BaseJobProvider.search_all_titles
# ---------------------------------------------------------------------------

class TestSearchAllTitles:
    def test_returns_one_result_per_title(self):
        provider = _AlwaysSucceedProvider()
        results = provider.search_all_titles(
            ["Python Developer", "Data Scientist", "LLM Engineer"], AppConfig()
        )
        assert len(results) == 3

    def test_unavailable_provider_returns_unavailable_status(self):
        provider = _UnavailableProvider()
        results = provider.search_all_titles(["Python Developer"], AppConfig())
        assert results[0].status == ProviderStatus.UNAVAILABLE

    def test_unavailable_provider_does_not_call_search_title(self):
        """search_title on _UnavailableProvider raises AssertionError — must not be called."""
        provider = _UnavailableProvider()
        # Should not raise
        results = provider.search_all_titles(["Python Developer"], AppConfig())
        assert results[0].status == ProviderStatus.UNAVAILABLE

    def test_unhandled_exception_becomes_failed_result(self):
        """An unhandled exception inside search_title must be caught and become FAILED."""
        provider = _AlwaysFailProvider()
        results = provider.search_all_titles(["Python Developer"], AppConfig())
        assert results[0].status == ProviderStatus.FAILED
        assert "Simulated provider crash" in (results[0].error_detail or "")

    def test_success_records_are_returned(self):
        provider = _AlwaysSucceedProvider(records_per_title=3)
        results = provider.search_all_titles(["Python Developer"], AppConfig())
        assert results[0].result_count == 3

    def test_empty_titles_list(self):
        provider = _AlwaysSucceedProvider()
        results = provider.search_all_titles([], AppConfig())
        assert results == []
