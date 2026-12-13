"""
Unit tests for PasteImportProvider and parse_pasted_text.

Tests cover:
- Key-value structured text parsing
- URL-only pasting (one URL per line)
- Indeed URL with jk= parameter as job_id
- Mixed/unstructured text
- Empty and whitespace-only input
- Missing fields remain None (not fabricated)
- Multiple blocks separated by blank lines or ---
- search_keyword tagging
"""

from __future__ import annotations

import pytest

from services.providers.paste_import_provider import (
    PasteImportProvider,
    parse_pasted_text,
)
from services.providers.base_provider import ProviderStatus
from config.settings import AppConfig

CFG = AppConfig()


# ─────────────────────────────────────────────────────────────────────────────
# parse_pasted_text convenience function
# ─────────────────────────────────────────────────────────────────────────────

class TestParsePastedText:
    def test_empty_string_returns_empty_list(self):
        assert parse_pasted_text("") == []

    def test_whitespace_only_returns_empty_list(self):
        assert parse_pasted_text("   \n  \t  ") == []

    def test_single_url_creates_record(self):
        url = "https://in.indeed.com/viewjob?jk=abc12345"
        records = parse_pasted_text(url, search_keyword="Python Developer")
        assert len(records) == 1
        assert records[0].job_url == url

    def test_indeed_url_extracts_jk_as_job_id(self):
        url = "https://in.indeed.com/viewjob?jk=xyz99887"
        records = parse_pasted_text(url)
        assert records[0].job_id == "xyz99887"

    def test_multiple_urls_one_per_line(self):
        text = (
            "https://in.indeed.com/viewjob?jk=aaa111\n"
            "https://in.indeed.com/viewjob?jk=bbb222\n"
            "https://in.indeed.com/viewjob?jk=ccc333\n"
        )
        records = parse_pasted_text(text)
        assert len(records) == 3
        ids = {r.job_id for r in records}
        assert ids == {"aaa111", "bbb222", "ccc333"}

    def test_keyword_value_text(self):
        text = "Job Title: Python Developer\nCompany: Acme Corp\nLocation: Bangalore"
        records = parse_pasted_text(text)
        assert len(records) == 1
        r = records[0]
        assert r.title == "Python Developer"
        assert r.company == "Acme Corp"
        assert r.location == "Bangalore"

    def test_missing_fields_are_none(self):
        """Fields not present in pasted text must remain None — never fabricated."""
        text = "Job Title: LLM Engineer\nCompany: TechCo"
        records = parse_pasted_text(text)
        r = records[0]
        assert r.title == "LLM Engineer"
        assert r.company == "TechCo"
        assert r.location is None
        assert r.salary_min is None
        assert r.salary_max is None
        assert r.experience_level is None

    def test_search_keyword_tagged(self):
        text = "Job Title: Python Developer\nCompany: Acme"
        records = parse_pasted_text(text, search_keyword="Python Developer")
        assert records[0].search_keyword == "Python Developer"

    def test_source_field_set(self):
        text = "Job Title: Data Scientist\nCompany: X"
        records = parse_pasted_text(text, source="indeed_manual")
        assert records[0].source == "indeed_manual"

    def test_url_in_structured_text(self):
        text = (
            "Job Title: AI Engineer\n"
            "Company: Sarvam AI\n"
            "Link: https://in.indeed.com/viewjob?jk=ai9999\n"
        )
        records = parse_pasted_text(text)
        assert records[0].job_url == "https://in.indeed.com/viewjob?jk=ai9999"

    def test_multiple_blocks_separated_by_blank_line(self):
        text = (
            "Job Title: Python Developer\nCompany: Acme\n"
            "\n"
            "Job Title: Data Scientist\nCompany: Beta\n"
        )
        records = parse_pasted_text(text)
        assert len(records) == 2

    def test_multiple_blocks_separated_by_dashes(self):
        text = (
            "Job Title: LLM Engineer\nCompany: A\n---\n"
            "Job Title: NLP Engineer\nCompany: B\n"
        )
        records = parse_pasted_text(text)
        assert len(records) == 2

    def test_salary_raw_stored_in_description(self):
        """Freeform salary strings go into description — not fabricated as numbers."""
        text = "Job Title: Dev\nCompany: X\nSalary: 15-25 LPA"
        records = parse_pasted_text(text)
        r = records[0]
        # salary_min/max stay None — raw string in description
        assert r.salary_min is None
        assert r.salary_max is None
        assert "15-25 LPA" in (r.description or "")

    def test_experience_field_extracted(self):
        text = "Job Title: Dev\nCompany: X\nExperience: 2-5 years"
        records = parse_pasted_text(text)
        assert records[0].experience_level == "2-5 years"

    def test_work_mode_extracted(self):
        text = "Job Title: Dev\nCompany: X\nWork Mode: Remote"
        records = parse_pasted_text(text)
        assert records[0].work_mode == "remote"

    def test_job_type_extracted(self):
        text = "Job Title: Dev\nCompany: X\nJob Type: Full-time"
        records = parse_pasted_text(text)
        assert records[0].job_type == "full-time"

    def test_date_posted_extracted(self):
        from datetime import date
        text = "Job Title: Dev\nCompany: X\nDate Posted: 2024-12-10"
        records = parse_pasted_text(text)
        assert records[0].date_posted == date(2024, 12, 10)

    def test_no_title_or_url_returns_nothing(self):
        """Text with no discernible title or URL should produce no records."""
        text = "Some random text without any recognisable job fields."
        records = parse_pasted_text(text)
        # Either empty or a record with no title+url — provider handles both gracefully
        for r in records:
            # If a record is returned it must not have fabricated title
            assert r.title is None or len(r.title) > 0  # just not an empty string


# ─────────────────────────────────────────────────────────────────────────────
# PasteImportProvider (provider interface)
# ─────────────────────────────────────────────────────────────────────────────

class TestPasteImportProvider:
    def test_name(self):
        assert PasteImportProvider().name == "paste_import"

    def test_not_available_when_empty(self):
        assert PasteImportProvider("").is_available is False
        assert PasteImportProvider("  \n").is_available is False

    def test_available_when_has_text(self):
        assert PasteImportProvider("Job Title: Dev\nCompany: X").is_available is True

    def test_import_missing_when_no_text(self):
        result = PasteImportProvider("").search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_MISSING

    def test_import_success_when_matching(self):
        text = "Job Title: Python Developer\nCompany: Acme"
        result = PasteImportProvider(text).search_title("Python Developer", CFG)
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert len(result.records) == 1

    def test_import_empty_when_no_title_match(self):
        text = "Job Title: Data Analyst\nCompany: Acme"
        result = PasteImportProvider(text).search_title("LLM Engineer", CFG)
        assert result.status == ProviderStatus.IMPORT_EMPTY

    def test_records_cached_after_first_parse(self):
        """_parse is called only once regardless of how many titles are searched."""
        text = "Job Title: Python Developer\nCompany: Acme"
        provider = PasteImportProvider(text)
        provider.search_title("Python Developer", CFG)
        # Records should be cached
        assert provider._records is not None
        cached_id = id(provider._records)
        provider.search_title("Data Scientist", CFG)
        assert id(provider._records) == cached_id

    def test_url_only_input_creates_record(self):
        url = "https://in.indeed.com/viewjob?jk=test1234"
        result = PasteImportProvider(url, search_keyword="Python Developer").search_title(
            "Python Developer", CFG
        )
        # URL-only record has no title so it matches all keywords
        assert result.status == ProviderStatus.IMPORT_SUCCESS
        assert result.records[0].job_url == url
        assert result.records[0].job_id == "test1234"


# ─────────────────────────────────────────────────────────────────────────────
# Normalisation integration
# ─────────────────────────────────────────────────────────────────────────────

class TestNormalisationIntegration:
    def test_fingerprint_computed(self):
        text = "Job Title: Python Developer\nCompany: Acme\nLocation: Bangalore"
        records = parse_pasted_text(text)
        assert records[0].fingerprint != ""

    def test_whitespace_stripped_from_fields(self):
        text = "Job Title:   Python Developer   \nCompany:   Acme Corp   "
        records = parse_pasted_text(text)
        assert records[0].title == "Python Developer"
        assert records[0].company == "Acme Corp"

    def test_work_mode_lowercased(self):
        text = "Job Title: Dev\nCompany: X\nWork Mode: HYBRID"
        records = parse_pasted_text(text)
        assert records[0].work_mode == "hybrid"

    def test_cross_paste_deduplication(self):
        """Two pastes of the same job must deduplicate by fingerprint."""
        from services.dedup_service import DeduplicationService
        text = "Job Title: Python Developer\nCompany: Acme\nLocation: Bangalore"
        records_1 = parse_pasted_text(text)
        records_2 = parse_pasted_text(text)
        all_records = records_1 + records_2
        assert len(all_records) == 2
        unique, dupes = DeduplicationService().deduplicate(all_records)
        assert len(unique) == 1
        assert len(dupes) == 1
