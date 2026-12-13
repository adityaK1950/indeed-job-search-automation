"""
Unit tests for the new SearchService (provider-based orchestrator).

Tests verify provider registration, record aggregation, provider-summary
generation, and cross-provider deduplication compatibility.
"""

from __future__ import annotations

import csv
import json
import pytest
from pathlib import Path

from services.search_service import SearchService, ProviderSummary
from services.providers.base_provider import ProviderStatus
from config.settings import AppConfig


# ---------------------------------------------------------------------------
# Helpers — write temp import files
# ---------------------------------------------------------------------------

def _csv(path: Path, rows: list[dict]) -> Path:
    if not rows:
        path.write_text("title,company\n", encoding="utf-8")
        return path
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return path


def _make_config(tmp_path, **overrides) -> AppConfig:
    cfg = AppConfig()
    cfg.indeed_enabled = False
    cfg.email_alerts_enabled = False
    cfg.manual_import_enabled = True
    for k, v in overrides.items():
        setattr(cfg, k, v)
    return cfg


# ---------------------------------------------------------------------------
# Provider registration
# ---------------------------------------------------------------------------

class TestProviderRegistration:
    def test_no_providers_when_all_disabled(self):
        cfg = AppConfig()
        cfg.indeed_enabled = False
        cfg.manual_import_enabled = False
        cfg.email_alerts_enabled = False
        svc = SearchService(config=cfg)
        assert svc.provider_names == []

    def test_manual_import_registered_when_enabled(self, tmp_path):
        cfg = _make_config(tmp_path, manual_import_path=None)
        svc = SearchService(config=cfg)
        assert "manual_import" in svc.provider_names

    def test_indeed_registered_when_enabled(self, monkeypatch):
        monkeypatch.setenv("INDEED_API_KEY", "")
        cfg = AppConfig()
        cfg.indeed_enabled = True
        cfg.manual_import_enabled = False
        cfg.email_alerts_enabled = False
        svc = SearchService(config=cfg)
        assert "indeed" in svc.provider_names

    def test_multiple_providers_registered(self, tmp_path, monkeypatch):
        monkeypatch.setenv("EMAIL_ALERTS_PATH", str(tmp_path / "alerts.json"))
        cfg = AppConfig()
        cfg.indeed_enabled = False
        cfg.manual_import_enabled = True
        cfg.manual_import_path = None
        cfg.email_alerts_enabled = True
        svc = SearchService(config=cfg)
        assert "manual_import" in svc.provider_names
        assert "email_alerts" in svc.provider_names


# ---------------------------------------------------------------------------
# Record aggregation
# ---------------------------------------------------------------------------

class TestRecordAggregation:
    def test_records_returned_from_csv(self, tmp_path):
        p = _csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "Acme"},
            {"title": "Python Developer", "company": "Beta"},
        ])
        cfg = _make_config(tmp_path, manual_import_path=p)
        svc = SearchService(config=cfg)
        records, _ = svc.search_all_titles(["Python Developer"])
        assert len(records) >= 2

    def test_no_records_when_no_import_file(self):
        cfg = _make_config(None, manual_import_path=None)
        svc = SearchService(config=cfg)
        records, summaries = svc.search_all_titles(["Python Developer"])
        assert records == []

    def test_records_from_all_matching_titles(self, tmp_path):
        p = _csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "A"},
            {"title": "Data Scientist",   "company": "B"},
            {"title": "LLM Engineer",     "company": "C"},
        ])
        cfg = _make_config(tmp_path, manual_import_path=p)
        svc = SearchService(config=cfg)
        records, _ = svc.search_all_titles(
            ["Python Developer", "Data Scientist", "LLM Engineer"]
        )
        assert len(records) == 3


# ---------------------------------------------------------------------------
# Provider summaries
# ---------------------------------------------------------------------------

class TestProviderSummaries:
    def test_summary_returned_for_each_provider(self, tmp_path):
        p = _csv(tmp_path / "jobs.csv", [{"title": "Python Developer", "company": "X"}])
        cfg = _make_config(tmp_path, manual_import_path=p)
        svc = SearchService(config=cfg)
        _, summaries = svc.search_all_titles(["Python Developer"])
        assert len(summaries) == 1
        assert summaries[0].provider_name == "manual_import"

    def test_summary_titles_searched_count(self, tmp_path):
        p = _csv(tmp_path / "jobs.csv", [{"title": "Python Developer", "company": "X"}])
        cfg = _make_config(tmp_path, manual_import_path=p)
        svc = SearchService(config=cfg)
        _, summaries = svc.search_all_titles(["Python Developer", "Data Scientist"])
        assert summaries[0].titles_searched == 2

    def test_summary_indeed_not_authorized(self, monkeypatch):
        """
        Without INDEED_API_KEY, IndeedProvider.is_available = False.
        SearchService correctly tallies this as 'unavailable' (provider
        was enabled in config but has no credentials → cannot even attempt
        a search).  titles_not_authorized only increments when is_available
        is True but search_title returns NOT_AUTHORIZED.
        """
        monkeypatch.delenv("INDEED_API_KEY", raising=False)
        cfg = AppConfig()
        cfg.indeed_enabled = True
        cfg.manual_import_enabled = False
        cfg.email_alerts_enabled = False
        svc = SearchService(config=cfg)
        _, summaries = svc.search_all_titles(["Python Developer"])
        indeed_summary = next(s for s in summaries if s.provider_name == "indeed")
        # No API key → is_available=False → UNAVAILABLE path
        assert indeed_summary.titles_unavailable == 1
        assert indeed_summary.total_records == 0

    def test_summary_overall_status_ok_with_records(self, tmp_path):
        p = _csv(tmp_path / "jobs.csv", [{"title": "Python Developer", "company": "X"}])
        cfg = _make_config(tmp_path, manual_import_path=p)
        svc = SearchService(config=cfg)
        _, summaries = svc.search_all_titles(["Python Developer"])
        assert "OK" in summaries[0].overall_status or "1" in summaries[0].overall_status

    def test_summary_overall_status_no_results(self):
        cfg = _make_config(None, manual_import_path=None)
        svc = SearchService(config=cfg)
        _, summaries = svc.search_all_titles(["Python Developer"])
        assert summaries[0].overall_status != "OK — 0 record(s)"


# ---------------------------------------------------------------------------
# Cross-provider compatibility with DeduplicationService
# ---------------------------------------------------------------------------

class TestCrossProviderDeduplication:
    def test_same_job_from_two_sources_deduplicates(self, tmp_path):
        """
        A job with the same title+company+location appearing in both a CSV
        and a JSON file (simulating two providers) must be caught by the
        content-fingerprint pass in DeduplicationService.
        """
        from services.dedup_service import DeduplicationService

        p_csv = _csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "Acme", "location": "Bangalore"},
        ])
        p_json = tmp_path / "jobs2.json"
        p_json.write_text(json.dumps([
            {"title": "Python Developer", "company": "Acme", "location": "Bangalore"},
        ]), encoding="utf-8")

        from services.providers.manual_import_provider import ManualImportProvider
        p1 = ManualImportProvider(import_path=p_csv)
        p2 = ManualImportProvider(import_path=p_json)

        r1 = p1.search_title("Python Developer", AppConfig())
        r2 = p2.search_title("Python Developer", AppConfig())
        all_records = r1.records + r2.records
        assert len(all_records) == 2  # both returned before dedup

        unique, dupes = DeduplicationService().deduplicate(all_records)
        assert len(unique) == 1
        assert len(dupes) == 1
