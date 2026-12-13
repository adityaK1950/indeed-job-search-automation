"""
Unit tests for ReportGenerator.

Tests verify that the HTML output file is created, contains expected content,
and handles edge cases (zero jobs, missing fields) without crashing.
"""

from __future__ import annotations

import pytest
from datetime import datetime
from pathlib import Path

from models.job import NormalisedJobRecord, JobRecord, ApplicationStatus
from reports.report_generator import ReportGenerator
from config.settings import AppConfig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_record(
    job_id: str = "jk001",
    title: str = "Python Developer",
    company: str = "TechCorp India",
    location: str = "Bangalore, Karnataka",
    job_type: str = "fulltime",
    work_mode: str = "remote",
    description: str = "Build awesome Python services.",
    job_url: str = "https://in.indeed.com/viewjob?jk=jk001",
    date_posted: str = "2024-01-10",
    search_keyword: str = "Python Developer",
) -> NormalisedJobRecord:
    from datetime import date
    raw = JobRecord(
        job_id=job_id,
        title=title,
        company=company,
        location=location,
        job_type=job_type,
        work_mode=work_mode,
        description=description,
        job_url=job_url,
        date_posted=date.fromisoformat(date_posted),
        search_keyword=search_keyword,
        date_found=datetime(2024, 1, 15, 10, 0),
    )
    return NormalisedJobRecord.from_raw(raw)


def _default_config(tmp_path) -> AppConfig:
    cfg = AppConfig()
    cfg.output_dir = tmp_path
    cfg.report_title = "Test Report"
    cfg.open_report_after_run = False
    return cfg


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestReportGeneration:
    def test_file_is_created(self, tmp_path):
        cfg = _default_config(tmp_path)
        output = tmp_path / "test_report.html"
        gen = ReportGenerator(cfg)
        result = gen.generate(
            unique_records=[_make_record()],
            duplicate_count=0,
            total_raw_count=1,
            failed_titles=[],
            output_path=output,
            generated_at=datetime(2024, 1, 15, 10, 0),
        )
        assert result.exists()
        assert result.stat().st_size > 0

    def test_html_contains_job_title(self, tmp_path):
        cfg = _default_config(tmp_path)
        output = tmp_path / "test_report.html"
        gen = ReportGenerator(cfg)
        gen.generate(
            unique_records=[_make_record(title="LLM Engineer")],
            duplicate_count=0,
            total_raw_count=1,
            failed_titles=[],
            output_path=output,
        )
        html = output.read_text(encoding="utf-8")
        assert "LLM Engineer" in html

    def test_html_contains_summary_numbers(self, tmp_path):
        cfg = _default_config(tmp_path)
        output = tmp_path / "test_report.html"
        gen = ReportGenerator(cfg)
        gen.generate(
            unique_records=[_make_record()],
            duplicate_count=5,
            total_raw_count=10,
            failed_titles=[],
            output_path=output,
        )
        html = output.read_text(encoding="utf-8")
        assert "10" in html   # total_raw
        assert "5" in html    # duplicate_count

    def test_empty_records_generates_valid_html(self, tmp_path):
        cfg = _default_config(tmp_path)
        output = tmp_path / "test_report_empty.html"
        gen = ReportGenerator(cfg)
        gen.generate(
            unique_records=[],
            duplicate_count=0,
            total_raw_count=0,
            failed_titles=[],
            output_path=output,
        )
        html = output.read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in html
        assert "No jobs" in html or "0" in html  # empty-state or zero count

    def test_failed_titles_shown_in_report(self, tmp_path):
        cfg = _default_config(tmp_path)
        output = tmp_path / "test_report_failed.html"
        gen = ReportGenerator(cfg)
        gen.generate(
            unique_records=[],
            duplicate_count=0,
            total_raw_count=0,
            failed_titles=["RAG Developer", "LLM Engineer"],
            output_path=output,
        )
        html = output.read_text(encoding="utf-8")
        assert "RAG Developer" in html
        assert "LLM Engineer" in html

    def test_xss_escaping(self, tmp_path):
        """
        Malicious content in job fields must not appear as raw executable HTML
        outside the JSON data block.  Jinja2's autoescape covers the template
        rendering; the JSON block legitimately contains the escaped string.
        """
        cfg = _default_config(tmp_path)
        output = tmp_path / "test_xss.html"
        malicious_title = '<script>alert("xss")</script>'
        malicious = _make_record(
            title=malicious_title,
            company='"><img src=x onerror=alert(1)>',
        )
        gen = ReportGenerator(cfg)
        gen.generate(
            unique_records=[malicious],
            duplicate_count=0,
            total_raw_count=1,
            failed_titles=[],
            output_path=output,
        )
        html = output.read_text(encoding="utf-8")
        # The raw <script>alert… tag must NOT appear as executable HTML
        # (Jinja2 autoescape converts < to &lt; in template-rendered sections)
        # It may appear JSON-encoded inside the ALL_JOBS data block — that is safe.
        # We check that it is not rendered as a raw, unescaped <script> outside quotes.
        import re
        # Find occurrences outside of JS string literals (quoted in JSON)
        raw_script_outside_json = re.search(
            r'(?<!["\'])(<script>alert)',  # not preceded by a quote
            html
        )
        assert raw_script_outside_json is None, (
            "Malicious <script> tag found outside JSON string context"
        )

    def test_multiple_records(self, tmp_path):
        cfg = _default_config(tmp_path)
        output = tmp_path / "test_multi.html"
        records = [_make_record(job_id=f"jk{i}", title=f"Job {i}") for i in range(10)]
        gen = ReportGenerator(cfg)
        gen.generate(
            unique_records=records,
            duplicate_count=2,
            total_raw_count=12,
            failed_titles=[],
            output_path=output,
        )
        html = output.read_text(encoding="utf-8")
        # All 10 job titles should appear in the embedded JSON
        for i in range(10):
            assert f"Job {i}" in html

    def test_report_title_in_output(self, tmp_path):
        cfg = _default_config(tmp_path)
        cfg.report_title = "My Custom Report Title"
        output = tmp_path / "test_title.html"
        gen = ReportGenerator(cfg)
        gen.generate(
            unique_records=[],
            duplicate_count=0,
            total_raw_count=0,
            failed_titles=[],
            output_path=output,
        )
        html = output.read_text(encoding="utf-8")
        assert "My Custom Report Title" in html
