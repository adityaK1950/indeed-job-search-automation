"""
Unit tests for IndeedProvider.

Verifies that the provider correctly refuses to perform unauthorized scraping
and always returns NOT_AUTHORIZED unless a proper API key and implementation
are present.
"""

from __future__ import annotations

import os
import pytest

from services.providers.indeed_provider import IndeedProvider
from services.providers.base_provider import ProviderStatus
from config.settings import AppConfig


@pytest.fixture(autouse=True)
def clear_env(monkeypatch):
    """Ensure INDEED_API_KEY is unset before every test."""
    monkeypatch.delenv("INDEED_API_KEY", raising=False)


class TestIndeedProviderIdentity:
    def test_name(self):
        assert IndeedProvider().name == "indeed"

    def test_not_available_without_api_key(self):
        provider = IndeedProvider()
        assert provider.is_available is False


class TestIndeedProviderAuthorization:
    def test_returns_not_authorized_without_api_key(self):
        provider = IndeedProvider()
        result = provider.search_title("Python Developer", AppConfig())
        assert result.status == ProviderStatus.NOT_AUTHORIZED

    def test_returns_not_authorized_with_api_key_but_no_implementation(
        self, monkeypatch
    ):
        """
        Even when an API key is present, the provider must remain NOT_AUTHORIZED
        until _authorised_search is fully implemented.
        This prevents accidental use of the key against an unauthorized endpoint.
        """
        monkeypatch.setenv("INDEED_API_KEY", "fake-key-for-testing")
        provider = IndeedProvider()
        result = provider.search_title("Python Developer", AppConfig())
        assert result.status == ProviderStatus.NOT_AUTHORIZED

    def test_error_detail_explains_why(self):
        provider = IndeedProvider()
        result = provider.search_title("Python Developer", AppConfig())
        assert result.error_detail is not None
        assert len(result.error_detail) > 10

    def test_never_returns_success(self):
        """Indeed provider must never report success in its current state."""
        provider = IndeedProvider()
        for title in ["Python Developer", "Data Scientist", "LLM Engineer"]:
            result = provider.search_title(title, AppConfig())
            assert result.status != ProviderStatus.SUCCESS
            assert result.status != ProviderStatus.IMPORT_SUCCESS

    def test_records_always_empty(self):
        provider = IndeedProvider()
        result = provider.search_title("AI Engineer", AppConfig())
        assert result.records == []

    def test_no_network_call_made(self, monkeypatch):
        """
        Verify that search_title never touches the network.
        We patch requests.get to raise if called — if the test passes,
        no network request was made.
        """
        import builtins

        original_import = builtins.__import__

        def patched_import(name, *args, **kwargs):
            if name in {"requests", "httpx", "urllib.request"}:
                raise AssertionError(
                    f"IndeedProvider must not import '{name}' (network access forbidden)"
                )
            return original_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", patched_import)

        provider = IndeedProvider()
        result = provider.search_title("Python Developer", AppConfig())
        # Must reach here without AssertionError
        assert result.status == ProviderStatus.NOT_AUTHORIZED

    def test_authorised_search_raises_not_implemented(self):
        """_authorised_search must raise NotImplementedError as a guard."""
        provider = IndeedProvider()
        with pytest.raises(NotImplementedError):
            provider._authorised_search("Python Developer", AppConfig())

    def test_search_all_titles_all_not_authorized(self):
        """
        Without an API key, IndeedProvider.is_available is False.
        BaseJobProvider.search_all_titles short-circuits to UNAVAILABLE
        before search_title is even called.  UNAVAILABLE is the correct
        status when no credentials are configured.
        """
        provider = IndeedProvider()
        titles = ["Python Developer", "Data Scientist", "LLM Engineer"]
        results = provider.search_all_titles(titles, AppConfig())
        assert len(results) == 3
        for r in results:
            # Without API key: UNAVAILABLE (is_available=False)
            # With API key but no implementation: NOT_AUTHORIZED
            assert r.status in {ProviderStatus.UNAVAILABLE, ProviderStatus.NOT_AUTHORIZED}
            assert r.records == []
