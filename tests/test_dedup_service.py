"""
Unit tests for DeduplicationService.

Tests verify that the three deduplication passes (job_id, URL, fingerprint)
work correctly and that the first occurrence of each record is always kept.
"""

from __future__ import annotations

import pytest
from datetime import datetime

from models.job import NormalisedJobRecord, JobRecord
from services.dedup_service import DeduplicationService, _canonical_url


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_record(
    job_id=None,
    job_url=None,
    title="Python Developer",
    company="Acme",
    location="Bangalore",
) -> NormalisedJobRecord:
    raw = JobRecord(
        job_id=job_id,
        job_url=job_url,
        title=title,
        company=company,
        location=location,
        date_found=datetime(2024, 1, 15),
    )
    return NormalisedJobRecord.from_raw(raw)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestDeduplicationByJobId:
    def test_same_job_id_is_duplicate(self):
        r1 = _make_record(job_id="abc123", title="Python Developer")
        r2 = _make_record(job_id="abc123", title="Python Dev")  # same id, different title
        unique, dupes = DeduplicationService().deduplicate([r1, r2])
        assert len(unique) == 1
        assert len(dupes) == 1

    def test_different_job_ids_are_unique(self):
        r1 = _make_record(job_id="id1")
        r2 = _make_record(job_id="id2")
        unique, dupes = DeduplicationService().deduplicate([r1, r2])
        assert len(unique) == 2
        assert len(dupes) == 0

    def test_first_occurrence_is_kept(self):
        r1 = _make_record(job_id="same", title="First")
        r2 = _make_record(job_id="same", title="Second")
        unique, _ = DeduplicationService().deduplicate([r1, r2])
        assert unique[0].title == "First"


class TestDeduplicationByUrl:
    def test_same_url_is_duplicate(self):
        url = "https://in.indeed.com/viewjob?jk=abc123"
        r1 = _make_record(job_url=url, title="Dev A")
        r2 = _make_record(job_url=url, title="Dev B")
        unique, dupes = DeduplicationService().deduplicate([r1, r2])
        assert len(unique) == 1
        assert len(dupes) == 1

    def test_tracking_params_stripped_for_comparison(self):
        url1 = "https://in.indeed.com/viewjob?jk=abc123&from=web&vjs=3"
        url2 = "https://in.indeed.com/viewjob?jk=abc123&from=mobile"
        r1 = _make_record(job_url=url1)
        r2 = _make_record(job_url=url2)
        # jk param is not in tracking list — both URLs retain jk=abc123 so they should match
        unique, dupes = DeduplicationService().deduplicate([r1, r2])
        assert len(unique) == 1

    def test_different_urls_are_unique(self):
        # Use distinct title+company+location so fingerprints differ too
        r1 = _make_record(job_url="https://example.com/job/1", title="Job Alpha", company="Firm A")
        r2 = _make_record(job_url="https://example.com/job/2", title="Job Beta", company="Firm B")
        unique, _ = DeduplicationService().deduplicate([r1, r2])
        assert len(unique) == 2


class TestDeduplicationByFingerprint:
    def test_same_title_company_location_is_duplicate(self):
        r1 = _make_record(title="Python Developer", company="Acme", location="Bangalore")
        r2 = _make_record(title="Python Developer", company="Acme", location="Bangalore")
        unique, dupes = DeduplicationService().deduplicate([r1, r2])
        assert len(unique) == 1
        assert len(dupes) == 1

    def test_different_location_is_unique(self):
        r1 = _make_record(title="Python Developer", company="Acme", location="Bangalore")
        r2 = _make_record(title="Python Developer", company="Acme", location="Mumbai")
        unique, _ = DeduplicationService().deduplicate([r1, r2])
        assert len(unique) == 2

    def test_different_company_is_unique(self):
        r1 = _make_record(title="Data Scientist", company="Acme", location="Delhi")
        r2 = _make_record(title="Data Scientist", company="Beta Inc", location="Delhi")
        unique, _ = DeduplicationService().deduplicate([r1, r2])
        assert len(unique) == 2


class TestDeduplicationEdgeCases:
    def test_empty_list(self):
        unique, dupes = DeduplicationService().deduplicate([])
        assert unique == []
        assert dupes == []

    def test_single_record(self):
        r = _make_record(job_id="only")
        unique, dupes = DeduplicationService().deduplicate([r])
        assert len(unique) == 1
        assert len(dupes) == 0

    def test_all_different(self):
        records = [
            _make_record(job_id=f"id-{i}", title=f"Job {i}", company=f"Co {i}")
            for i in range(10)
        ]
        unique, dupes = DeduplicationService().deduplicate(records)
        assert len(unique) == 10
        assert len(dupes) == 0

    def test_cross_keyword_duplicates(self):
        """
        The same job posted under two different search keywords should be
        caught by the fingerprint pass.
        """
        r1 = _make_record(title="AI Engineer", company="TechCo", location="Pune")
        r2 = _make_record(title="AI Engineer", company="TechCo", location="Pune")
        r1.search_keyword = "AI/ML Engineer"
        r2.search_keyword = "Applied AI Engineer"
        unique, dupes = DeduplicationService().deduplicate([r1, r2])
        assert len(unique) == 1


# ---------------------------------------------------------------------------
# Tests — URL canonicalisation helper
# ---------------------------------------------------------------------------

class TestCanonicalUrl:
    def test_strips_fragment(self):
        url = "https://example.com/job#section"
        assert "#" not in _canonical_url(url)

    def test_strips_tracking_params(self):
        url = "https://in.indeed.com/viewjob?jk=abc&from=web&vjs=3"
        canon = _canonical_url(url)
        assert "from=" not in canon
        assert "vjs=" not in canon
        assert "jk=abc" in canon

    def test_lowercases_domain(self):
        url = "HTTPS://IN.INDEED.COM/viewjob?jk=abc"
        canon = _canonical_url(url)
        assert "in.indeed.com" in canon
