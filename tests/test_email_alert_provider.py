"""
Unit tests for EmailAlertProvider.

Tests cover JSON and plain-text export parsing, field extraction,
missing-path handling and error resilience.
"""

from __future__ import annotations

import json
import pytest
from pathlib import Path

from services.providers.email_alert_provider import EmailAlertProvider
from services.providers.base_provider import ProviderStatus
from config.settings import AppConfig

CFG = AppConfig()


# ---------------------------------------------------------------------------
# No path configured
# ---------------------------------------------------------------------------

class TestNoPath:
    def test_import_missing_when_no_path(self):
        provider = EmailAlertProvider(alerts_path=None)
        result = provider.search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_MISSING

    def test_error_detail_mentions_env_var(self):
        provider = EmailAlertProvider(alerts_path=None)
        result = provider.search_title("Python Developer", CFG)
        assert "EMAIL_ALERTS_PATH" in (result.error_detail or "")


# ---------------------------------------------------------------------------
# JSON email export
# ---------------------------------------------------------------------------

class TestJsonEmailExport:
    def _write(self, path: Path, data) -> Path:
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_json_array_import(self, tmp_path):
        p = self._write(tmp_path / "alerts.json", [
            {"title": "Python Developer", "company": "Acme"}
        ])
        result = EmailAlertProvider(alerts_path=p).search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert len(result.records) == 1

    def test_json_alerts_key(self, tmp_path):
        p = self._write(tmp_path / "alerts.json", {
            "alerts": [{"title": "Data Scientist", "company": "Beta"}]
        })
        result = EmailAlertProvider(alerts_path=p).search_title("Data Scientist", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS

    def test_json_no_match_returns_empty(self, tmp_path):
        p = self._write(tmp_path / "alerts.json", [
            {"title": "Data Analyst", "company": "Gamma"}
        ])
        result = EmailAlertProvider(alerts_path=p).search_title("LLM Engineer", CFG)
        assert result.status == ProviderStatus.IMPORT_EMPTY

    def test_json_field_extraction(self, tmp_path):
        p = self._write(tmp_path / "alerts.json", [
            {
                "title": "NLP Engineer",
                "company": "TechCo",
                "location": "Pune",
                "url": "https://example.com/job/1",
                "date_posted": "2024-12-01",
            }
        ])
        result = EmailAlertProvider(alerts_path=p).search_title("NLP Engineer", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        rec = result.records[0]
        assert rec.company == "TechCo"
        assert rec.location == "Pune"
        assert rec.job_url == "https://example.com/job/1"


# ---------------------------------------------------------------------------
# Plain-text email export
# ---------------------------------------------------------------------------

class TestTextEmailExport:
    def _write_text(self, path: Path, content: str) -> Path:
        path.write_text(content, encoding="utf-8")
        return path

    def test_text_single_job_block(self, tmp_path):
        content = "Job Title: Python Developer\nCompany: Acme\nLocation: Bangalore\n---\n"
        p = self._write_text(tmp_path / "alerts.txt", content)
        result = EmailAlertProvider(alerts_path=p).search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert result.records[0].title == "Python Developer"

    def test_text_multiple_blocks(self, tmp_path):
        content = (
            "Job Title: Python Developer\nCompany: Acme\n---\n"
            "Job Title: Data Scientist\nCompany: Beta\n---\n"
        )
        p = self._write_text(tmp_path / "alerts.txt", content)
        result = EmailAlertProvider(alerts_path=p).search_title("Data Scientist", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert result.records[0].title == "Data Scientist"

    def test_text_link_field_extracted(self, tmp_path):
        content = "Job Title: LLM Engineer\nLink: https://example.com/job/42\n---\n"
        p = self._write_text(tmp_path / "alerts.txt", content)
        result = EmailAlertProvider(alerts_path=p).search_title("LLM Engineer", CFG)
        assert result.records[0].job_url == "https://example.com/job/42"

    def test_text_empty_file_returns_empty(self, tmp_path):
        p = self._write_text(tmp_path / "alerts.txt", "")
        provider = EmailAlertProvider(alerts_path=p)
        result = provider.search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_EMPTY

    def test_text_unsupported_format_fails(self, tmp_path):
        p = tmp_path / "alerts.pdf"
        p.write_bytes(b"PDF content")
        provider = EmailAlertProvider(alerts_path=p)
        result = provider.search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.FAILED

    def test_name(self):
        assert EmailAlertProvider().name == "email_alerts"
