"""
Core data model for a single job listing.

``JobRecord`` is the raw, lightly-normalised record produced by the extraction
layer.  ``NormalisedJobRecord`` is the fully cleaned version used by the
deduplication, filtering and reporting layers.

The two classes are intentionally separate so that normalisation failures are
explicit rather than silent.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Application status enum
# ---------------------------------------------------------------------------


class ApplicationStatus(str, Enum):
    """Tracks the user's progress against a specific listing."""

    NOT_APPLIED = "Not Applied"
    SAVED = "Saved"
    APPLIED = "Applied"
    INTERVIEW = "Interview"
    REJECTED = "Rejected"
    OFFER = "Offer"


# ---------------------------------------------------------------------------
# Raw job record — produced by the search/extraction layer
# ---------------------------------------------------------------------------


@dataclass
class JobRecord:
    """
    A job listing as returned (and lightly cleaned) by the search service.

    All fields are optional because availability varies across job boards and
    individual postings.  The ``search_keyword`` field records which of the 25
    configured titles triggered this result.
    """

    # Identifiers
    job_id: Optional[str] = None           # board-native ID, e.g. Indeed jk param
    job_url: Optional[str] = None

    # Core fields
    title: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None

    # Compensation
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    salary_interval: Optional[str] = None  # yearly / monthly / hourly

    # Classification
    job_type: Optional[str] = None         # fulltime, parttime, contract …
    work_mode: Optional[str] = None        # remote, hybrid, onsite
    experience_level: Optional[str] = None

    # Dates
    date_posted: Optional[date] = None
    date_found: datetime = field(default_factory=datetime.now)

    # Search metadata
    search_keyword: Optional[str] = None
    source: str = "unknown"  # set by each provider, e.g. "manual_import", "indeed"

    # User-facing
    application_status: ApplicationStatus = ApplicationStatus.NOT_APPLIED

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------

    def salary_display(self) -> str:
        """Human-readable salary string, or empty string when not available."""
        if self.salary_min is None and self.salary_max is None:
            return ""
        currency = self.salary_currency or ""
        interval = self.salary_interval or ""
        if self.salary_min is not None and self.salary_max is not None:
            return f"{currency} {self.salary_min:,.0f} – {self.salary_max:,.0f} / {interval}".strip()
        value = self.salary_min if self.salary_min is not None else self.salary_max
        return f"{currency} {value:,.0f} / {interval}".strip()

    def to_dict(self) -> dict:
        """Serialise to a plain dict suitable for Jinja2 template rendering."""
        return {
            "job_id": self.job_id or "",
            "job_url": self.job_url or "",
            "title": self.title or "",
            "company": self.company or "",
            "location": self.location or "",
            "description": self.description or "",
            "salary": self.salary_display(),
            "job_type": self.job_type or "",
            "work_mode": self.work_mode or "",
            "experience_level": self.experience_level or "",
            "date_posted": self.date_posted.isoformat() if self.date_posted else "",
            "date_found": self.date_found.strftime("%Y-%m-%d %H:%M"),
            "search_keyword": self.search_keyword or "",
            "source": self.source,
            "application_status": self.application_status.value,
        }


# ---------------------------------------------------------------------------
# Normalised job record — produced by the normalisation layer
# ---------------------------------------------------------------------------


@dataclass
class NormalisedJobRecord(JobRecord):
    """
    A ``JobRecord`` that has been cleaned and enriched.

    Adds:
    - ``fingerprint`` — a stable content hash used for deduplication.
    - Normalised text fields (lowercased, stripped, None-coerced).
    """

    fingerprint: str = ""

    @classmethod
    def from_raw(cls, raw: JobRecord) -> "NormalisedJobRecord":
        """
        Produce a NormalisedJobRecord from a raw JobRecord.

        Normalisation rules
        -------------------
        - Strip leading/trailing whitespace from all string fields.
        - Coerce empty strings to None.
        - Lowercase ``job_type``, ``work_mode``, ``experience_level``.
        - Clean ``location`` (strip extra whitespace, commas).
        - Compute a content fingerprint for deduplication.
        """
        def _strip(v: Optional[str]) -> Optional[str]:
            if v is None:
                return None
            cleaned = v.strip()
            return cleaned if cleaned else None

        def _lower_strip(v: Optional[str]) -> Optional[str]:
            v = _strip(v)
            return v.lower() if v else None

        def _clean_location(v: Optional[str]) -> Optional[str]:
            v = _strip(v)
            if not v:
                return None
            # Collapse multiple spaces and trailing commas
            v = re.sub(r"\s+", " ", v)
            v = v.strip(", ")
            return v if v else None

        normed = cls(
            job_id=_strip(raw.job_id),
            job_url=_strip(raw.job_url),
            title=_strip(raw.title),
            company=_strip(raw.company),
            location=_clean_location(raw.location),
            description=_strip(raw.description),
            salary_min=raw.salary_min,
            salary_max=raw.salary_max,
            salary_currency=_strip(raw.salary_currency),
            salary_interval=_lower_strip(raw.salary_interval),
            job_type=_lower_strip(raw.job_type),
            work_mode=_lower_strip(raw.work_mode),
            experience_level=_lower_strip(raw.experience_level),
            date_posted=raw.date_posted,
            date_found=raw.date_found,
            search_keyword=_strip(raw.search_keyword),
            source=raw.source,
            application_status=raw.application_status,
        )
        normed.fingerprint = _compute_fingerprint(normed)
        return normed


# ---------------------------------------------------------------------------
# Fingerprinting
# ---------------------------------------------------------------------------


def _compute_fingerprint(record: JobRecord) -> str:
    """
    Produce a stable MD5 hex-digest that uniquely identifies a job listing.

    Priority strategy
    -----------------
    1. If a board-native ``job_id`` is present, it alone determines the
       fingerprint (most precise).
    2. Otherwise fall back to a content hash of (title + company + location),
       normalised to lower-case, which catches cross-keyword duplicates that
       have no ID.

    MD5 is used for speed, not security.
    """
    if record.job_id:
        key = f"id::{record.job_id}"
    else:
        title = (record.title or "").lower().strip()
        company = (record.company or "").lower().strip()
        location = (record.location or "").lower().strip()
        key = f"content::{title}::{company}::{location}"

    return hashlib.md5(key.encode("utf-8")).hexdigest()  # noqa: S324
