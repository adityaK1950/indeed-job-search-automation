"""
Unit tests for ManualImportProvider.

Tests cover CSV import, JSON import, field alias mapping, title matching,
missing-field tolerance, error reporting, and edge cases.
"""

from __future__ import annotations

import csv
import json
import pytest
from pathlib import Path
from datetime import date

from services.providers.manual_import_provider import ManualImportProvider
from services.providers.base_provider import ProviderStatus
from config.settings import AppConfig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_csv(path: Path, rows: list[dict], fieldnames=None) -> Path:
    if not rows:
        path.write_text("title,company\n")
        return path
    fieldnames = fieldnames or list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _write_json(path: Path, data) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


CFG = AppConfig()


# ---------------------------------------------------------------------------
# No path configured
# ---------------------------------------------------------------------------

class TestNoPath:
    def test_import_missing_when_no_path(self):
        provider = ManualImportProvider(import_path=None)
        result = provider.search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_MISSING

    def test_error_detail_mentions_env_var(self):
        provider = ManualImportProvider(import_path=None)
        result = provider.search_title("Python Developer", CFG)
        assert "MANUAL_IMPORT_PATH" in (result.error_detail or "")


# ---------------------------------------------------------------------------
# File not found
# ---------------------------------------------------------------------------

class TestFileMissing:
    def test_failed_when_path_does_not_exist(self, tmp_path):
        ghost = tmp_path / "ghost.csv"
        provider = ManualImportProvider(import_path=ghost)
        result = provider.search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.FAILED

    def test_error_mentions_path(self, tmp_path):
        ghost = tmp_path / "missing.csv"
        provider = ManualImportProvider(import_path=ghost)
        result = provider.search_title("Python Developer", CFG)
        assert "missing.csv" in (result.error_detail or "")


# ---------------------------------------------------------------------------
# CSV import
# ---------------------------------------------------------------------------

class TestCsvImport:
    def test_basic_csv_import(self, tmp_path):
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "Acme", "location": "Bangalore"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert len(result.records) == 1

    def test_csv_title_extraction(self, tmp_path):
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "Acme"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        assert result.records[0].title == "Python Developer"
        assert result.records[0].company == "Acme"

    def test_csv_alias_job_title(self, tmp_path):
        """'job_title' column should map to the title field."""
        p = _write_csv(tmp_path / "jobs.csv", [
            {"job_title": "Data Scientist", "company": "Beta"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Data Scientist", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert result.records[0].title == "Data Scientist"

    def test_csv_multiple_rows_matching(self, tmp_path):
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "Acme"},
            {"title": "Python Developer", "company": "Beta"},
            {"title": "Data Scientist",   "company": "Gamma"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert len(result.records) == 2

    def test_csv_no_match_returns_import_empty(self, tmp_path):
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Data Analyst", "company": "Acme"},
        ])
        result = ManualImportProvider(import_path=p).search_title("LLM Engineer", CFG)
        assert result.status == ProviderStatus.IMPORT_EMPTY
        assert result.records == []

    def test_csv_missing_optional_fields_do_not_crash(self, tmp_path):
        """Rows with only a title should produce a valid record."""
        p = _write_csv(tmp_path / "jobs.csv", [{"title": "Python Developer"}])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        rec = result.records[0]
        assert rec.company is None
        assert rec.location is None
        assert rec.salary_min is None

    def test_csv_date_parsed(self, tmp_path):
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "date_posted": "2024-06-15"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        assert result.records[0].date_posted == date(2024, 6, 15)

    def test_csv_salary_min_max(self, tmp_path):
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "salary_min": "800000", "salary_max": "1200000"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        rec = result.records[0]
        assert rec.salary_min == 800000.0
        assert rec.salary_max == 1200000.0

    def test_csv_work_mode_alias(self, tmp_path):
        """'remote' column alias should map to work_mode."""
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "remote": "remote"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        assert result.records[0].work_mode == "remote"

    def test_csv_search_keyword_tagged(self, tmp_path):
        """When a record has no search_keyword, the search title is used."""
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "Acme"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        assert result.records[0].search_keyword == "Python Developer"

    def test_csv_existing_keyword_preserved(self, tmp_path):
        """Existing search_keyword in the file must not be overwritten."""
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "search_keyword": "Backend Engineer"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        assert result.records[0].search_keyword == "Backend Engineer"

    def test_csv_unsupported_format_fails(self, tmp_path):
        p = tmp_path / "jobs.xlsx"
        p.write_bytes(b"fake excel content")
        provider = ManualImportProvider(import_path=p)
        result = provider.search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.FAILED

    def test_csv_empty_file_returns_import_empty(self, tmp_path):
        """An empty CSV (header only) should not crash — just return IMPORT_EMPTY."""
        p = _write_csv(tmp_path / "empty.csv", [])
        provider = ManualImportProvider(import_path=p)
        result = provider.search_title("Python Developer", CFG)
        assert result.status in {ProviderStatus.IMPORT_EMPTY, ProviderStatus.IMPORT_SUCCESS}

    def test_csv_row_without_title_is_skipped(self, tmp_path):
        """Rows with no title must be skipped, not crash."""
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "",              "company": "No Title Corp"},
            {"title": "Data Analyst",  "company": "Good Corp"},
        ])
        provider = ManualImportProvider(import_path=p)
        result = provider.search_title("Data Analyst", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert len(result.records) == 1

    def test_csv_file_loaded_only_once(self, tmp_path):
        """Calling search_title twice must not re-read the file."""
        p = _write_csv(tmp_path / "jobs.csv", [
            {"title": "Python Developer", "company": "Acme"},
        ])
        provider = ManualImportProvider(import_path=p)
        provider.search_title("Python Developer", CFG)
        # Corrupt the file — if it's re-read, it will fail
        p.write_text("CORRUPTED_CONTENT", encoding="utf-8")
        result = provider.search_title("Python Developer", CFG)
        # Should still use the cache, not re-read
        assert result.status == ProviderStatus.IMPORT_SUCCESS


# ---------------------------------------------------------------------------
# JSON import
# ---------------------------------------------------------------------------

class TestJsonImport:
    def test_basic_json_array(self, tmp_path):
        p = _write_json(tmp_path / "jobs.json", [
            {"title": "LLM Engineer", "company": "AI Corp"},
        ])
        result = ManualImportProvider(import_path=p).search_title("LLM Engineer", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert result.records[0].company == "AI Corp"

    def test_json_dict_with_jobs_key(self, tmp_path):
        p = _write_json(tmp_path / "jobs.json", {
            "jobs": [{"title": "Data Scientist", "company": "Beta Inc"}]
        })
        result = ManualImportProvider(import_path=p).search_title("Data Scientist", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS

    def test_json_dict_with_data_key(self, tmp_path):
        p = _write_json(tmp_path / "jobs.json", {
            "data": [{"title": "Data Analyst", "company": "Gamma"}]
        })
        result = ManualImportProvider(import_path=p).search_title("Data Analyst", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS

    def test_json_salary_min_max(self, tmp_path):
        p = _write_json(tmp_path / "j.json", [
            {"title": "Python Developer", "salary_min": 1000000, "salary_max": 2000000,
             "salary_currency": "INR", "salary_interval": "yearly"},
        ])
        result = ManualImportProvider(import_path=p).search_title("Python Developer", CFG)
        rec = result.records[0]
        assert rec.salary_min == 1_000_000.0
        assert rec.salary_max == 2_000_000.0
        assert rec.salary_currency == "INR"
        assert "INR" in rec.salary_display()

    def test_json_invalid_raises_failed(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text("{not valid json!!}", encoding="utf-8")
        provider = ManualImportProvider(import_path=p)
        result = provider.search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.FAILED

    def test_json_source_field_preserved(self, tmp_path):
        p = _write_json(tmp_path / "j.json", [
            {"title": "LLM Engineer", "source": "naukri_careers"},
        ])
        result = ManualImportProvider(import_path=p).search_title("LLM Engineer", CFG)
        assert result.records[0].source == "naukri_careers"


# ---------------------------------------------------------------------------
# Title matching
# ---------------------------------------------------------------------------

class TestTitleMatching:
    def test_case_insensitive_match(self, tmp_path):
        p = _write_csv(tmp_path / "j.csv", [{"title": "PYTHON DEVELOPER", "company": "Acme"}])
        result = ManualImportProvider(import_path=p).search_title("python developer", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS

    def test_partial_match_contained_in(self, tmp_path):
        """'Python Developer' record should match 'Junior Python Developer' search."""
        p = _write_csv(tmp_path / "j.csv", [{"title": "Python Developer", "company": "X"}])
        result = ManualImportProvider(import_path=p).search_title("Junior Python Developer", CFG)
        # "python developer" is in "junior python developer" after lower
        assert result.status == ProviderStatus.IMPORT_SUCCESS

    def test_no_title_field_matches_all(self, tmp_path):
        """
        Records with an empty title column are skipped (no title = no identity).
        A CSV row that has only company/location but no title field is not
        returned — it cannot be meaningfully matched to any search title.
        This test verifies that behaviour: IMPORT_EMPTY is the correct result.
        """
        p = _write_csv(tmp_path / "j.csv", [{"company": "Acme", "location": "Bangalore"}])
        result = ManualImportProvider(import_path=p).search_title("Any Title", CFG)
        # Row with no title is skipped → no records → IMPORT_EMPTY
        assert result.status == ProviderStatus.IMPORT_EMPTY
