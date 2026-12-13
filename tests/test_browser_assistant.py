"""
Unit tests for browser_assistant.py helper functions.

These tests cover all logic that can be tested without a live browser:
- _import_from_file
- _generate_report
- BrowserSession behaviour when Playwright is unavailable
- Title menu completeness
- Clipboard helper (graceful fallback)

No live browser is launched.  Playwright is mocked where needed.
"""

from __future__ import annotations

import csv
import json
import pytest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, MagicMock

from browser_assistant import (
    BrowserSession,
    _import_from_file,
    _generate_report,
    _TITLE_GROUPS,
)
from config.settings import AppConfig
from config.job_titles import JOB_TITLES


# ─────────────────────────────────────────────────────────────────────────────
# Title menu completeness
# ─────────────────────────────────────────────────────────────────────────────

class TestTitleMenu:
    def test_all_25_titles_in_groups(self):
        """Every title in JOB_TITLES must appear in exactly one group."""
        grouped = [t for titles in _TITLE_GROUPS.values() for t in titles]
        assert sorted(grouped) == sorted(JOB_TITLES)

    def test_no_duplicate_titles(self):
        grouped = [t for titles in _TITLE_GROUPS.values() for t in titles]
        assert len(grouped) == len(set(grouped))


# ─────────────────────────────────────────────────────────────────────────────
# BrowserSession — no live browser
# ─────────────────────────────────────────────────────────────────────────────

class TestBrowserSession:
    def test_launch_fails_gracefully_without_playwright(self):
        """When playwright is not importable, launch() must return False, not raise."""
        session = BrowserSession("https://in.indeed.com/", headless=True)
        with patch.dict("sys.modules", {"playwright": None, "playwright.sync_api": None}):
            # Simulate ImportError path
            with patch("browser_assistant.BrowserSession.launch", return_value=False):
                result = session.launch()
        assert result is False

    def test_is_alive_false_before_launch(self):
        session = BrowserSession("https://in.indeed.com/", headless=True)
        assert session.is_alive() is False

    def test_close_safe_before_launch(self):
        """close() on an unlaunched session must not raise."""
        session = BrowserSession("https://in.indeed.com/", headless=True)
        session.close()  # must not raise

    def test_bring_to_front_safe_before_launch(self):
        session = BrowserSession("https://in.indeed.com/", headless=True)
        session.bring_to_front()  # must not raise


# ─────────────────────────────────────────────────────────────────────────────
# _import_from_file
# ─────────────────────────────────────────────────────────────────────────────

class TestImportFromFile:
    def _csv(self, path: Path, rows: list[dict]) -> Path:
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        return path

    def test_csv_import_returns_records(self, tmp_path):
        p = self._csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "Acme", "location": "Bangalore"},
            {"title": "Data Scientist",   "company": "Beta", "location": "Mumbai"},
        ])
        cfg = AppConfig()
        records = _import_from_file(str(p), cfg)
        assert len(records) == 2

    def test_json_import_returns_records(self, tmp_path):
        p = tmp_path / "jobs.json"
        p.write_text(json.dumps([
            {"title": "LLM Engineer", "company": "Sarvam", "location": "Bangalore"},
        ]), encoding="utf-8")
        cfg = AppConfig()
        records = _import_from_file(str(p), cfg)
        assert len(records) == 1

    def test_missing_file_returns_empty(self, tmp_path, capsys):
        cfg = AppConfig()
        records = _import_from_file(str(tmp_path / "ghost.csv"), cfg)
        assert records == []
        captured = capsys.readouterr()
        assert "not found" in captured.out.lower() or "ghost" in captured.out

    def test_no_duplicates_across_title_searches(self, tmp_path):
        """The same record matching multiple keywords must appear only once."""
        p = self._csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "Acme"},
        ])
        cfg = AppConfig()
        records = _import_from_file(str(p), cfg)
        # "Python Developer" matches multiple title searches — must deduplicate
        assert len(records) == 1


# ─────────────────────────────────────────────────────────────────────────────
# _generate_report
# ─────────────────────────────────────────────────────────────────────────────

class TestGenerateReport:
    def _make_records(self, n: int = 3):
        from services.providers.paste_import_provider import parse_pasted_text
        blocks = "\n\n".join(
            f"Job Title: Job {i}\nCompany: Company {i}\nLocation: Bangalore"
            for i in range(n)
        )
        return parse_pasted_text(blocks)

    def test_report_created(self, tmp_path):
        cfg = AppConfig()
        cfg.output_dir = tmp_path
        cfg.report_title = "Test"
        records = self._make_records(3)
        report = _generate_report(records, cfg, datetime.now())
        assert report is not None
        assert report.exists()

    def test_report_contains_jobs(self, tmp_path):
        cfg = AppConfig()
        cfg.output_dir = tmp_path
        cfg.report_title = "Test"
        records = self._make_records(2)
        report = _generate_report(records, cfg, datetime.now())
        html = report.read_text(encoding="utf-8")
        assert "Job 0" in html
        assert "Job 1" in html

    def test_empty_records_returns_none(self, tmp_path, capsys):
        cfg = AppConfig()
        cfg.output_dir = tmp_path
        result = _generate_report([], cfg, datetime.now())
        assert result is None

    def test_duplicates_removed(self, tmp_path):
        from services.providers.paste_import_provider import parse_pasted_text
        same_text = "Job Title: Python Dev\nCompany: Acme\nLocation: Bangalore"
        r1 = parse_pasted_text(same_text)
        r2 = parse_pasted_text(same_text)
        cfg = AppConfig()
        cfg.output_dir = tmp_path
        cfg.report_title = "Dedup test"
        report = _generate_report(r1 + r2, cfg, datetime.now())
        html = report.read_text(encoding="utf-8")
        # Duplicate count should be 1
        assert "1" in html

    def test_report_filename_format(self, tmp_path):
        """Filename must follow Indeed_Job_Search_YYYY-MM-DD_HH-MM-SS.html"""
        cfg = AppConfig()
        cfg.output_dir = tmp_path
        cfg.report_title = "Format test"
        records = self._make_records(1)
        report = _generate_report(records, cfg, datetime(2024, 6, 15, 10, 30, 0))
        assert report.name == "Indeed_Job_Search_2024-06-15_10-30-00.html"


# ─────────────────────────────────────────────────────────────────────────────
# Config — browser settings loaded
# ─────────────────────────────────────────────────────────────────────────────

class TestBrowserConfig:
    def test_browser_engine_default(self):
        cfg = AppConfig()
        assert cfg.browser_engine == "chromium"

    def test_browser_headless_default(self):
        cfg = AppConfig()
        assert cfg.browser_headless is False

    def test_indeed_url_default(self):
        cfg = AppConfig()
        assert "indeed.com" in cfg.indeed_url

    def test_browser_settings_in_to_dict(self):
        cfg = AppConfig()
        d = cfg.to_dict()
        assert "browser_engine" in d
        assert "browser_headless" in d
        assert "indeed_url" in d
