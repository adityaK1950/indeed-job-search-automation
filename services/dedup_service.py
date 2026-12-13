"""
Deduplication service — removes duplicate job listings.

Three-pass strategy
-------------------
1. **Job-ID dedup** — exact match on the board-native ``job_id``.
2. **URL dedup** — normalised canonical URL match (strips tracking params).
3. **Content dedup** — content fingerprint match (title + company + location).

The first occurrence of a record (by search order) is always kept.  Later
occurrences with the same ID/URL/fingerprint are discarded and tallied.

The strategy is strictly non-destructive: no record is modified; only the
set of retained records changes.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

from models.job import NormalisedJobRecord

logger = logging.getLogger(__name__)

# Query parameters that are tracking-only and do not identify a unique job
_TRACKING_PARAMS = frozenset({
    "from", "vjs", "tk", "fccid", "jsa", "advn", "ad", "vjk",
    "acatk", "pub", "xkcb", "xpse",
})


class DeduplicationService:
    """Remove duplicate NormalisedJobRecord objects from a list."""

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def deduplicate(
        self, records: list[NormalisedJobRecord]
    ) -> tuple[list[NormalisedJobRecord], list[NormalisedJobRecord]]:
        """
        Partition *records* into (unique, duplicates).

        Records are processed in input order; the first occurrence of each
        identity is kept and subsequent duplicates are tagged and returned
        in the ``duplicates`` list.

        Returns
        -------
        tuple[list[NormalisedJobRecord], list[NormalisedJobRecord]]
            - Unique records (first occurrence of each job).
            - Duplicate records (all subsequent occurrences).
        """
        seen_ids: set[str] = set()
        seen_urls: set[str] = set()
        seen_fingerprints: set[str] = set()

        unique: list[NormalisedJobRecord] = []
        duplicates: list[NormalisedJobRecord] = []

        for record in records:
            if self._is_duplicate(record, seen_ids, seen_urls, seen_fingerprints):
                duplicates.append(record)
            else:
                unique.append(record)
                # Register all identifiers so later records match
                if record.job_id:
                    seen_ids.add(record.job_id.lower())
                if record.job_url:
                    seen_urls.add(_canonical_url(record.job_url))
                if record.fingerprint:
                    seen_fingerprints.add(record.fingerprint)

        logger.info(
            "Deduplication: %d unique, %d duplicates (from %d total).",
            len(unique),
            len(duplicates),
            len(records),
        )
        return unique, duplicates

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _is_duplicate(
        record: NormalisedJobRecord,
        seen_ids: set[str],
        seen_urls: set[str],
        seen_fingerprints: set[str],
    ) -> bool:
        # Pass 1 — job ID
        if record.job_id and record.job_id.lower() in seen_ids:
            logger.debug("Duplicate by job_id: %s", record.job_id)
            return True

        # Pass 2 — URL
        if record.job_url:
            canon = _canonical_url(record.job_url)
            if canon in seen_urls:
                logger.debug("Duplicate by URL: %s", record.job_url)
                return True

        # Pass 3 — content fingerprint
        if record.fingerprint and record.fingerprint in seen_fingerprints:
            logger.debug(
                "Duplicate by fingerprint: title=%s company=%s",
                record.title,
                record.company,
            )
            return True

        return False


# ---------------------------------------------------------------------------
# URL normalisation
# ---------------------------------------------------------------------------


def _canonical_url(url: str) -> str:
    """
    Strip tracking-only query parameters and lowercase the netloc/path so that
    two URLs pointing to the same job page compare as equal even if they carry
    different tracking tokens.
    """
    try:
        parsed = urlparse(url.strip())
        params = {
            k: v
            for k, v in parse_qs(parsed.query, keep_blank_values=False).items()
            if k.lower() not in _TRACKING_PARAMS
        }
        clean_query = urlencode(sorted(params.items()), doseq=True)
        canonical = urlunparse((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/").lower(),
            parsed.params,
            clean_query,
            "",  # strip fragment
        ))
        return canonical
    except Exception:
        return url.lower().strip()
