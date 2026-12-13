"""Services package — search, extraction, filtering and deduplication."""

from .search_service import SearchService, ProviderSummary
from .extraction_service import ExtractionService
from .filter_service import FilterService
from .dedup_service import DeduplicationService

__all__ = [
    "SearchService",
    "ProviderSummary",
    "ExtractionService",
    "FilterService",
    "DeduplicationService",
]
