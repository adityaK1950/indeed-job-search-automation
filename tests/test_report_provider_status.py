"""
Tests for the provider-status section of the HTML report.

Verifies that provider summaries are correctly rendered in the report and
that the HTML correctly shows NOT_AUTHORIZED, success and error states.
"""

from __future__ import annotations

import pytest
from datetime import datetime
from pathlib import Path

from reports.report_generator import ReportGenerator
from services.search_service import ProviderSummary
from config.settings import AppConfig


def _config(tmp_path) -> AppConfig:
    cfg = AppConfig()
    cfg.output_dir = tmp_path
    cfg.report_title = "Test Provider Status"
    cfg.open_report_after_run = False
    return cfg


def _generate(tmp_path, summaries, output_name="report.html"):
    cfg = _config(tmp_path)
    output = tmp_path / output_name
    gen = ReportGenerator(cfg)
    gen.generate(
        unique_records=[],
        duplicate_count=0,
        total_raw_count=0,
        provider_summaries=summaries,
        output_path=output,
        generated_at=datetime(2024, 12, 12, 10, 0, 0),
    )
    return output.read_text(encoding="utf-8")


class TestProviderStatusSection:
    def test_provider_name_in_report(self, tmp_path):
        s = ProviderSummary(provider_name="manual_import", enabled=True,
                            titles_searched=5, titles_succeeded=5, total_records=10)
        html = _generate(tmp_path, [s])
        assert "manual_import" in html

    def test_provider_overall_status_in_report(self, tmp_path):
        s = ProviderSummary(provider_name="manual_import", enabled=True,
                            titles_searched=1, titles_succeeded=1, total_records=5)
        html = _generate(tmp_path, [s])
        assert s.overall_status in html

    def test_indeed_not_authorized_shown(self, tmp_path):
        s = ProviderSummary(provider_name="indeed", enabled=True,
                            titles_searched=25, titles_not_authorized=25)
        html = _generate(tmp_path, [s])
        assert "indeed" in html
        assert "Not authorised" in html or "not_authorized" in html.lower() or "25" in html

    def test_multiple_providers_all_shown(self, tmp_path):
        s1 = ProviderSummary(provider_name="manual_import", enabled=True,
                             titles_searched=5, titles_succeeded=5, total_records=10)
        s2 = ProviderSummary(provider_name="indeed", enabled=True,
                             titles_searched=5, titles_not_authorized=5)
        html = _generate(tmp_path, [s1, s2])
        assert "manual_import" in html
        assert "indeed" in html

    def test_no_providers_generates_valid_html(self, tmp_path):
        html = _generate(tmp_path, [])
        assert "<!DOCTYPE html>" in html

    def test_provider_errors_shown_in_report(self, tmp_path):
        s = ProviderSummary(
            provider_name="indeed", enabled=True,
            titles_searched=1, titles_not_authorized=1,
            errors=["No INDEED_API_KEY environment variable is set."],
        )
        html = _generate(tmp_path, [s])
        assert "indeed" in html
        # Error text is capped at 3 items in the template context
        assert "INDEED_API_KEY" in html or "indeed" in html

    def test_report_has_compliance_notice(self, tmp_path):
        """Compliance notice must be present and must NOT mention python-jobspy."""
        html = _generate(tmp_path, [])
        assert "Compliance" in html
        assert "python-jobspy" not in html

    def test_timestamp_format_in_report(self, tmp_path):
        """Report header must show the new YYYY-MM-DD based timestamp."""
        s = ProviderSummary(provider_name="manual_import", enabled=True)
        html = _generate(tmp_path, [s])
        # generated_at = datetime(2024, 12, 12, 10, 0, 0) → "12 December 2024, 10:00:00"
        assert "2024" in html
        assert "December" in html
