"""
Paste import provider — parse free-form pasted text into job records.

This provider handles the browser-assistant workflow:
the user copies job details from an Indeed job page (or any job posting)
and pastes them into the terminal.  Python extracts whatever fields it can
find and leaves the rest blank.

It also accepts a list of plain job URLs: paste one URL per line and the
provider creates a minimal record for each URL so the user can fill in
details later.

Nothing is fabricated.  Fields the parser cannot locate remain None.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Optional
from pathlib import Path

from models.job import JobRecord, NormalisedJobRecord, ApplicationStatus
from .base_provider import BaseJobProvider, ProviderResult, ProviderStatus
from .manual_import_provider import ManualImportProvider

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Regex patterns used when scanning pasted text
# ---------------------------------------------------------------------------

# Indeed job URL — captures the jk= parameter as a natural job ID
_RE_INDEED_URL = re.compile(
    r"https?://(?:in\.indeed\.com|indeed\.com)/(?:viewjob|rc/clk)[^\s\"'<>]*",
    re.IGNORECASE,
)
# Any HTTPS URL (fallback)
_RE_ANY_URL = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
# Indeed jk parameter
_RE_JK = re.compile(r"[?&]jk=([A-Za-z0-9]+)", re.IGNORECASE)

# Key-value patterns that appear in pasted job text:
#   "Job Title: Python Developer"  or  "Title  Python Developer"
_RE_KV = re.compile(
    r"^(?P<key>[A-Za-z][A-Za-z\s/_-]{0,30}?)\s*[:–-]\s*(?P<value>.+)$",
    re.MULTILINE,
)

# Canonical label → model field
_LABEL_MAP: dict[str, str] = {
    "job title": "title",
    "title": "title",
    "position": "title",
    "role": "title",
    "company": "company",
    "employer": "company",
    "organisation": "company",
    "organization": "company",
    "location": "location",
    "job location": "location",
    "city": "location",
    "experience": "experience_level",
    "experience level": "experience_level",
    "exp": "experience_level",
    "salary": "salary_raw",
    "compensation": "salary_raw",
    "ctc": "salary_raw",
    "job type": "job_type",
    "employment type": "job_type",
    "type": "job_type",
    "work mode": "work_mode",
    "work type": "work_mode",
    "remote": "work_mode",
    "workplace": "work_mode",
    "posted": "date_posted",
    "date posted": "date_posted",
    "posted date": "date_posted",
    "description": "description",
    "job description": "description",
    "about the role": "description",
    "url": "job_url",
    "link": "job_url",
    "apply link": "job_url",
    "job url": "job_url",
    "apply url": "job_url",
    "job id": "job_id",
    "id": "job_id",
    "keyword": "search_keyword",
    "search keyword": "search_keyword",
}


class PasteImportProvider(BaseJobProvider):
    """
    Provider that parses a string of pasted job text into NormalisedJobRecord objects.

    Typical use:
        1. User copies text from an Indeed job page.
        2. Pastes into the terminal prompt shown by browser_assistant.py.
        3. This provider extracts whatever fields are present.

    Parameters
    ----------
    pasted_text : str
        The raw text the user pasted.
    search_keyword : str | None
        The job title that was being searched when this text was collected.
    source : str
        Provider name shown in the report (default: "indeed_manual").
    """

    def __init__(
        self,
        pasted_text: str = "",
        search_keyword: Optional[str] = None,
        source: str = "indeed_manual",
    ) -> None:
        self._pasted_text = pasted_text
        self._search_keyword = search_keyword
        self._source = source
        self._records: Optional[list[NormalisedJobRecord]] = None

    @property
    def name(self) -> str:
        return "paste_import"

    @property
    def is_available(self) -> bool:
        return bool(self._pasted_text.strip())

    def search_title(self, title: str, config) -> ProviderResult:
        """Return all records parsed from the pasted text."""
        if not self.is_available:
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.IMPORT_MISSING,
                error_detail="No pasted text provided.",
            )
        if self._records is None:
            self._records = self._parse()

        matched = ManualImportProvider._filter_by_title(self._records, title)
        if matched:
            for rec in matched:
                if not rec.search_keyword:
                    rec.search_keyword = title
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.IMPORT_SUCCESS,
                records=matched,
            )
        return ProviderResult(
            provider_name=self.name,
            search_title=title,
            status=ProviderStatus.IMPORT_EMPTY,
        )

    # ------------------------------------------------------------------
    # Parsing logic
    # ------------------------------------------------------------------

    def _parse(self) -> list[NormalisedJobRecord]:
        """
        Parse self._pasted_text into a list of NormalisedJobRecord objects.

        Strategy:
        1. Split text into blocks (separated by blank lines or "---").
        2. For each block, run _parse_block().
        3. If the whole text looks like a list of plain URLs (one per line),
           create one minimal record per URL instead.
        """
        text = self._pasted_text.strip()
        if not text:
            return []

        # Detect URL-list mode: every non-empty line is a URL
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if lines and all(_RE_ANY_URL.match(l) for l in lines):
            return [r for l in lines for r in [self._url_to_record(l)] if r]

        # Split into blocks
        blocks = re.split(r"\n\s*(?:---+|\*\*\*+|===+)\s*\n|\n{2,}", text)
        records = []
        date_found = datetime.now()
        for block in blocks:
            block = block.strip()
            if not block:
                continue
            rec = self._parse_block(block, date_found)
            if rec:
                records.append(rec)

        # If nothing was parsed (unstructured blob), make one record from the whole text
        if not records:
            rec = self._parse_block(text, datetime.now())
            if rec:
                records = [rec]

        return records

    def _parse_block(self, block: str, date_found: datetime) -> Optional[NormalisedJobRecord]:
        """Parse one text block into a single NormalisedJobRecord."""
        mapped: dict[str, str] = {}

        # Extract URLs first (they don't follow key-value format)
        urls = _RE_INDEED_URL.findall(block)
        if not urls:
            urls = _RE_ANY_URL.findall(block)
        if urls:
            mapped["job_url"] = urls[0]
            # Extract Indeed jk= as job_id
            m = _RE_JK.search(urls[0])
            if m:
                mapped["job_id"] = m.group(1)

        # Extract key-value pairs
        for m in _RE_KV.finditer(block):
            key_raw = m.group("key").strip().lower()
            value = m.group("value").strip()
            if not value:
                continue
            # Skip if value looks like another key-value line (artefact)
            if len(value) > 300:
                value = value[:300] + "…"
            canonical = _LABEL_MAP.get(key_raw)
            if canonical and canonical not in mapped:
                mapped[canonical] = value

        # If we found nothing useful at all (no URL, no key-value), skip
        if not mapped:
            return None

        # Must have at least a title or a URL to be useful
        if "title" not in mapped and "job_url" not in mapped:
            return None

        # Build the record
        salary_raw = mapped.pop("salary_raw", None)
        description = mapped.get("description", "")
        if salary_raw and "salary" not in description.lower():
            description = (description + "\nSalary: " + salary_raw).strip()

        raw = JobRecord(
            job_id=mapped.get("job_id"),
            job_url=mapped.get("job_url"),
            title=mapped.get("title"),
            company=mapped.get("company"),
            location=mapped.get("location"),
            description=description or None,
            job_type=mapped.get("job_type"),
            work_mode=mapped.get("work_mode"),
            experience_level=mapped.get("experience_level"),
            date_posted=ManualImportProvider._coerce_date(mapped.get("date_posted")),
            date_found=date_found,
            search_keyword=self._search_keyword or mapped.get("search_keyword"),
            source=self._source,
            application_status=ApplicationStatus.NOT_APPLIED,
        )
        return NormalisedJobRecord.from_raw(raw)

    def _url_to_record(self, url: str) -> Optional[NormalisedJobRecord]:
        """Create a minimal record from a bare URL."""
        job_id = None
        m = _RE_JK.search(url)
        if m:
            job_id = m.group(1)
        raw = JobRecord(
            job_id=job_id,
            job_url=url,
            title=None,
            date_found=datetime.now(),
            search_keyword=self._search_keyword,
            source=self._source,
        )
        return NormalisedJobRecord.from_raw(raw)


# ---------------------------------------------------------------------------
# Public convenience function used by browser_assistant.py
# ---------------------------------------------------------------------------

def parse_pasted_text(
    text: str,
    search_keyword: Optional[str] = None,
    source: str = "indeed_manual",
) -> list[NormalisedJobRecord]:
    """
    Parse a string of pasted job text and return normalised records.

    This is the entry point used by the browser assistant.
    """
    provider = PasteImportProvider(
        pasted_text=text,
        search_keyword=search_keyword,
        source=source,
    )
    provider._records = provider._parse()
    return provider._records or []
