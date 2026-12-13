"""
Job-search provider sub-package.

Each provider implements ``BaseJobProvider`` and returns ``ProviderResult``
objects.  The ``SearchService`` discovers and runs all enabled providers
without knowing their internal implementation.
"""

from .base_provider import BaseJobProvider, ProviderResult, ProviderStatus
from .indeed_provider import IndeedProvider
from .indeed_playwright_provider import IndeedPlaywrightProvider
from .manual_import_provider import ManualImportProvider
from .email_alert_provider import EmailAlertProvider
from .paste_import_provider import PasteImportProvider, parse_pasted_text

__all__ = [
    "BaseJobProvider",
    "ProviderResult",
    "ProviderStatus",
    "IndeedProvider",
    "IndeedPlaywrightProvider",
    "ManualImportProvider",
    "EmailAlertProvider",
    "PasteImportProvider",
    "parse_pasted_text",
]
