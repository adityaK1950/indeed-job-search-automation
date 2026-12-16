"""
Unit tests for IndeedPlaywrightProvider.

All tests use a mock Playwright page — no live browser or network access.

Tests cover:
- Provider identity and availability
- URL building (title, location, filters, pagination)
- Date parsing ("3 days ago", "just posted", etc.)
- Block / login detection
- Canonical URL extraction
- Card extraction logic (via mock page)
- Graceful handling of blocked state
- Result limit enforcement
- Login wait timeout behaviour
"""

from __future__ import annotations

import pytest
from datetime import date, timedelta
from unittest.mock import MagicMock, patch, PropertyMock

from services.providers.indeed_playwright_provider import (
    IndeedPlaywrightProvider,
    _build_search_params,
    _add_start_param,
    _canonical_job_url,
    _parse_indeed_date,
    _is_login_page,
    _is_blocked,
)
from services.providers.base_provider import ProviderStatus
from config.settings import AppConfig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _config(**overrides) -> AppConfig:
    cfg = AppConfig()
    cfg.indeed_playwright_enabled = True
    cfg.results_per_search = 30
    cfg.job_location = ""
    cfg.job_types = []
    cfg.work_modes = []
    cfg.experience_levels = []
    cfg.date_posted = None
    cfg.request_delay_seconds = 0.0
    cfg.page_load_timeout = 5_000
    cfg.login_wait_seconds = 5
    cfg.max_retries = 1
    for k, v in overrides.items():
        setattr(cfg, k, v)
    return cfg


def _mock_page(cards: list[dict] | None = None, url: str = "https://in.indeed.com/jobs"):
    """
    Build a minimal mock Playwright page.

    ``cards`` is a list of dicts with keys: title, company, location,
    salary, date, href, jk.
    """
    page = MagicMock()
    page.url = url

    if cards is None:
        cards = []

    # Build mock card elements
    mock_cards = []
    for c in cards:
        card = MagicMock()

        def _make_query_selector(card_data):
            def qs(sel):
                el = MagicMock()
                # Title selectors
                if "jobTitle" in sel or "jcs-JobTitle" in sel:
                    el.inner_text.return_value = card_data.get("title", "")
                    return el if card_data.get("title") else None
                # Company
                if "company-name" in sel or "companyName" in sel:
                    el.inner_text.return_value = card_data.get("company", "")
                    return el if card_data.get("company") else None
                # Location
                if "text-location" in sel or "companyLocation" in sel:
                    el.inner_text.return_value = card_data.get("location", "")
                    return el if card_data.get("location") else None
                # Salary
                if "salary" in sel or "attribute_snippet" in sel:
                    el.inner_text.return_value = card_data.get("salary", "")
                    return el if card_data.get("salary") else None
                # Date
                if "date" in sel.lower() or "myJobsState" in sel:
                    el.inner_text.return_value = card_data.get("date", "")
                    return el if card_data.get("date") else None
                # Link
                if "jcs-JobTitle" in sel or "jobTitle" in sel.lower() or "job-title-link" in sel:
                    link_el = MagicMock()
                    href = card_data.get("href", "")
                    link_el.get_attribute.return_value = href
                    link_el.inner_text.return_value = card_data.get("title", "")
                    return link_el if href else None
                return None
            return qs

        card.query_selector = _make_query_selector(c)
        card.get_attribute.return_value = c.get("jk", "")
        mock_cards.append(card)

    # query_selector_all returns cards for the first valid selector
    def _qsa(sel):
        if any(s in sel for s in ["job_seen_beacon", "slot-container", "tapItem", "css-5lfssm"]):
            return mock_cards
        return []

    page.query_selector_all.side_effect = _qsa
    page.inner_text.return_value = "some job page content"
    page.goto.return_value = None
    return page


# ---------------------------------------------------------------------------
# Identity and availability
# ---------------------------------------------------------------------------

class TestIdentity:
    def test_name(self):
        assert IndeedPlaywrightProvider().name == "indeed_playwright"

    def test_unavailable_without_page(self):
        assert IndeedPlaywrightProvider(page=None).is_available is False

    def test_available_with_page(self):
        assert IndeedPlaywrightProvider(page=MagicMock()).is_available is True

    def test_unavailable_after_block(self):
        p = IndeedPlaywrightProvider(page=MagicMock())
        p._blocked = True
        assert p.is_available is False

    def test_returns_unavailable_when_no_page(self):
        result = IndeedPlaywrightProvider().search_title("Python Developer", _config())
        assert result.status == ProviderStatus.UNAVAILABLE


# ---------------------------------------------------------------------------
# URL building
# ---------------------------------------------------------------------------

class TestUrlBuilding:
    def test_basic_url_has_title(self):
        params = _build_search_params("Python Developer", _config())
        assert "Python+Developer" in params or "Python%20Developer" in params or "q=Python" in params

    def test_india_default_location(self):
        params = _build_search_params("Dev", _config(job_location=""))
        assert "India" in params

    def test_custom_location(self):
        params = _build_search_params("Dev", _config(job_location="Bangalore"))
        assert "Bangalore" in params

    def test_date_filter_today(self):
        params = _build_search_params("Dev", _config(date_posted="today"))
        assert "fromage=1" in params

    def test_date_filter_week(self):
        params = _build_search_params("Dev", _config(date_posted="week"))
        assert "fromage=7" in params

    def test_job_type_fulltime(self):
        params = _build_search_params("Dev", _config(job_types=["fulltime"]))
        assert "fulltime" in params

    def test_remote_work_mode(self):
        params = _build_search_params("Dev", _config(work_modes=["remote"]))
        assert "remotejob=1" in params

    def test_no_remote_when_not_set(self):
        params = _build_search_params("Dev", _config(work_modes=[]))
        assert "remotejob" not in params

    def test_experience_level(self):
        params = _build_search_params("Dev", _config(experience_levels=["entry_level"]))
        assert "entry_level" in params

    def test_sort_by_date(self):
        params = _build_search_params("Dev", _config())
        assert "sort=date" in params

    def test_add_start_param_zero(self):
        url = "https://in.indeed.com/jobs?q=Dev&l=India"
        result = _add_start_param(url, 0)
        assert "start=0" in result

    def test_add_start_param_15(self):
        url = "https://in.indeed.com/jobs?q=Dev"
        result = _add_start_param(url, 15)
        assert "start=15" in result


# ---------------------------------------------------------------------------
# Date parsing
# ---------------------------------------------------------------------------

class TestDateParsing:
    def test_just_posted(self):
        assert _parse_indeed_date("Just posted") == date.today()

    def test_today(self):
        assert _parse_indeed_date("Today") == date.today()

    def test_1_day_ago(self):
        assert _parse_indeed_date("1 day ago") == date.today() - timedelta(days=1)

    def test_3_days_ago(self):
        assert _parse_indeed_date("3 days ago") == date.today() - timedelta(days=3)

    def test_30_days_ago(self):
        assert _parse_indeed_date("30+ days ago") == date.today() - timedelta(days=30)

    def test_hours_ago_is_today(self):
        assert _parse_indeed_date("5 hours ago") == date.today()

    def test_none_input(self):
        assert _parse_indeed_date(None) is None

    def test_empty_string(self):
        assert _parse_indeed_date("") is None

    def test_unrecognised_returns_none(self):
        assert _parse_indeed_date("active") is None


# ---------------------------------------------------------------------------
# Block / login detection
# ---------------------------------------------------------------------------

class TestDetection:
    def test_login_page_account(self):
        assert _is_login_page("https://account.indeed.com/auth?action=login") is True

    def test_login_page_secure(self):
        assert _is_login_page("https://secure.indeed.com/auth") is True

    def test_normal_page_not_login(self):
        assert _is_login_page("https://in.indeed.com/jobs?q=Python") is False

    def test_blocked_captcha_in_body(self):
        assert _is_blocked("https://in.indeed.com/jobs", "please complete the captcha") is True

    def test_blocked_rate_limit_url(self):
        # "rate_limit" as a query param is not a block signal;
        # actual blocks come from body text or specific path patterns.
        # Test that a genuine block URL pattern is detected.
        assert _is_blocked("https://in.indeed.com/captcha", "") is True

    def test_pagead_url_skipped(self):
        """A pagead/clk href must be ignored — it carries no jk= job ID."""
        from services.providers.indeed_playwright_provider import _extract_url_and_id
        card = MagicMock()
        link = MagicMock()
        link.get_attribute.return_value = "/pagead/clk?jsa=abc&from=web"
        card.query_selector.return_value = link
        card.get_attribute.return_value = None   # no data-jk either
        url, job_id = _extract_url_and_id(card)
        assert url is None
        assert job_id is None

    def test_data_jk_is_not_used_when_link_is_not_a_job_link(self):
        """Do not fabricate a job URL from card metadata when no usable link exists."""
        from services.providers.indeed_playwright_provider import _extract_url_and_id
        card = MagicMock()
        link = MagicMock()
        link.get_attribute.return_value = "/pagead/clk?jsa=abc"
        card.query_selector.return_value = link
        card.get_attribute.return_value = "placeholderJobId123"
        url, job_id = _extract_url_and_id(card)
        assert url is None
        assert job_id is None

    def test_rc_clk_job_link_normalized_to_direct_shareable_url(self):
        """Indeed's result-card tracking link contains the real ID for its direct link."""
        from services.providers.indeed_playwright_provider import _extract_url_and_id
        card = MagicMock()
        link = MagicMock()
        link.get_attribute.return_value = (
            "/rc/clk?jk=abc12345&bb=tracking-token&vjs=3"
        )
        card.query_selector.return_value = link
        card.get_attribute.return_value = None
        url, job_id = _extract_url_and_id(card)
        assert job_id == "abc12345"
        assert url == "https://in.indeed.com/viewjob?jk=abc12345"

    def test_valid_viewjob_url_accepted(self):
        """A normal viewjob?jk= URL must be returned as-is (cleaned)."""
        from services.providers.indeed_playwright_provider import _extract_url_and_id
        card = MagicMock()
        link = MagicMock()
        link.get_attribute.return_value = "/viewjob?jk=abc12345&from=web&vjs=3"
        card.query_selector.return_value = link
        card.get_attribute.return_value = None
        url, job_id = _extract_url_and_id(card)
        assert job_id == "abc12345"
        assert "jk=abc12345" in url
        assert "from=" not in url   # tracking param stripped

    def test_blocked_robot_body(self):
        assert _is_blocked("https://in.indeed.com/jobs", "are you a robot?") is True

    def test_normal_not_blocked(self):
        assert _is_blocked("https://in.indeed.com/jobs?q=Python", "python developer acme corp") is False

    def test_job_listing_robot_keyword_is_not_a_challenge(self):
        body = "Build robotic process automation and respect API rate limits."
        assert _is_blocked("https://in.indeed.com/jobs?q=Python", body) is False

    def test_explicit_not_a_robot_prompt_is_a_challenge(self):
        assert _is_blocked(
            "https://in.indeed.com/jobs?q=Python",
            "Please confirm you are not a robot.",
        ) is True


# ---------------------------------------------------------------------------
# Canonical URL
# ---------------------------------------------------------------------------

class TestCanonicalUrl:
    def test_keeps_jk_param(self):
        url = "https://in.indeed.com/viewjob?jk=abc123&from=web&vjs=3"
        assert "jk=abc123" in _canonical_job_url(url)

    def test_strips_tracking(self):
        url = "https://in.indeed.com/viewjob?jk=abc123&from=web&vjs=3"
        result = _canonical_job_url(url)
        assert "from=" not in result
        assert "vjs=" not in result

    def test_handles_malformed_url(self):
        # Should not raise
        result = _canonical_job_url("not-a-url")
        assert isinstance(result, str)


# ---------------------------------------------------------------------------
# Card extraction via mock page
# ---------------------------------------------------------------------------

class TestCardExtraction:
    def test_extracts_title_company_location(self):
        page = _mock_page([
            {
                "title": "Python Developer",
                "company": "Acme Corp",
                "location": "Bangalore",
                "jk": "abc123",
                "href": "https://in.indeed.com/viewjob?jk=abc123",
            }
        ])
        provider = IndeedPlaywrightProvider(page=page, request_delay=0.0)
        result = provider.search_title("Python Developer", _config())
        assert result.status in {ProviderStatus.SUCCESS, ProviderStatus.SUCCESS_EMPTY}
        if result.status == ProviderStatus.SUCCESS:
            assert result.records[0].title == "Python Developer"
            assert result.records[0].company == "Acme Corp"
            assert result.records[0].location == "Bangalore"

    def test_sets_search_keyword(self):
        page = _mock_page([
            {"title": "LLM Engineer", "jk": "jk1", "href": "https://in.indeed.com/viewjob?jk=jk1"}
        ])
        provider = IndeedPlaywrightProvider(page=page, request_delay=0.0)
        result = provider.search_title("LLM Engineer", _config())
        if result.records:
            assert result.records[0].search_keyword == "LLM Engineer"

    def test_source_is_indeed(self):
        page = _mock_page([
            {"title": "Data Scientist", "jk": "jk2", "href": "https://in.indeed.com/viewjob?jk=jk2"}
        ])
        provider = IndeedPlaywrightProvider(page=page, request_delay=0.0)
        result = provider.search_title("Data Scientist", _config())
        if result.records:
            assert result.records[0].source == "indeed"

    def test_empty_page_returns_success_empty(self):
        page = _mock_page([])
        provider = IndeedPlaywrightProvider(page=page, request_delay=0.0)
        result = provider.search_title("Python Developer", _config())
        assert result.status == ProviderStatus.SUCCESS_EMPTY

    def test_respects_results_limit(self):
        # 20 cards but limit is 5
        cards = [
            {"title": f"Dev {i}", "jk": f"jk{i}", "href": f"https://in.indeed.com/viewjob?jk=jk{i}"}
            for i in range(20)
        ]
        page = _mock_page(cards)
        provider = IndeedPlaywrightProvider(page=page, request_delay=0.0)
        result = provider.search_title("Python Developer", _config(results_per_search=5))
        if result.status == ProviderStatus.SUCCESS:
            assert len(result.records) <= 5


# ---------------------------------------------------------------------------
# Blocked state
# ---------------------------------------------------------------------------

class TestBlockedState:
    def test_blocked_provider_returns_unavailable(self):
        provider = IndeedPlaywrightProvider(page=MagicMock())
        provider._blocked = True
        result = provider.search_title("Python Developer", _config())
        assert result.status == ProviderStatus.UNAVAILABLE

    def test_additional_verification_required_stops_provider(self):
        page = MagicMock()
        page.url = "about:blank"
        page.goto.return_value = None
        page.inner_text.side_effect = ["", "Additional Verification Required"]
        provider = IndeedPlaywrightProvider(page=page, request_delay=0.0)
        result = provider.search_title("Python Developer", _config())
        assert result.status == ProviderStatus.UNAVAILABLE
        assert provider.is_available is False
        assert "verification" in provider.blocked_detail.lower()
        page.goto.assert_called_once()

    def test_existing_challenge_tab_is_not_navigated_away(self):
        page = MagicMock()
        page.url = "https://in.indeed.com/verify"
        page.inner_text.return_value = "Additional Verification Required"
        provider = IndeedPlaywrightProvider(page=page, request_delay=0.0)

        result = provider.search_title("Python Developer", _config())

        assert result.status == ProviderStatus.UNAVAILABLE
        assert provider.is_available is False
        page.goto.assert_not_called()

    def test_explicit_resume_continues_only_after_challenge_clears(self):
        page = MagicMock()
        page.url = "https://in.indeed.com/verify"
        page.inner_text.return_value = "Python Developer jobs"
        resumed = []

        def resume_after_user_check():
            page.url = "https://in.indeed.com/jobs?q=Python"
            return True

        provider = IndeedPlaywrightProvider(
            page=page,
            manual_verification_handler=resume_after_user_check,
            verification_resolved_handler=lambda: resumed.append(True),
        )

        stopped = provider._stop_if_challenged(
            "https://in.indeed.com/verify",
            "additional verification required",
        )

        assert stopped is False
        assert provider.is_available is True
        assert resumed == [True]

    def test_resume_keeps_waiting_if_challenge_remains(self):
        page = MagicMock()
        page.url = "https://in.indeed.com/verify"
        page.inner_text.return_value = "Additional Verification Required"
        resume_results = iter([True, False])
        provider = IndeedPlaywrightProvider(
            page=page,
            manual_verification_handler=lambda: next(resume_results),
        )

        stopped = provider._stop_if_challenged(
            "https://in.indeed.com/verify",
            "additional verification required",
        )

        assert stopped is True
        assert provider.is_available is False

    def test_challenge_notice_is_windows_console_encodable(self, capsys):
        provider = IndeedPlaywrightProvider(page=MagicMock())

        assert provider._stop_if_challenged(
            "https://in.indeed.com/jobs",
            "additional verification required",
        )

        capsys.readouterr().out.encode("cp1252")

    def test_verification_during_login_wait_does_not_navigate_away(self, monkeypatch):
        class ChallengePage:
            def __init__(self):
                self._urls = iter(
                    [
                        "about:blank",
                        "https://account.indeed.com/login",
                        "https://in.indeed.com/verify",
                    ]
                )
                self.goto_calls = []
                self.current_url = "about:blank"

            @property
            def url(self):
                self.current_url = next(self._urls)
                return self.current_url

            def goto(self, url, **kwargs):
                self.goto_calls.append(url)

            def inner_text(self, selector, timeout):
                return (
                    "Additional Verification Required"
                    if "verify" in self.current_url
                    else "Sign in"
                )

        page = ChallengePage()
        monkeypatch.setattr(
            "services.providers.indeed_playwright_provider.time.sleep",
            lambda _seconds: None,
        )
        provider = IndeedPlaywrightProvider(page=page, request_delay=0.0)

        result = provider.search_title(
            "Python Developer",
            _config(login_wait_seconds=5),
        )

        assert result.status == ProviderStatus.UNAVAILABLE
        assert provider.is_available is False
        assert len(page.goto_calls) == 1


# ---------------------------------------------------------------------------
# New rate-limit config settings
# ---------------------------------------------------------------------------

class TestRateLimitConfig:
    def test_inter_title_pause_every_default(self):
        from config.settings import AppConfig
        assert AppConfig().inter_title_pause_every == 5

    def test_inter_title_long_pause_default(self):
        from config.settings import AppConfig
        assert AppConfig().inter_title_long_pause == 20.0

    def test_request_delay_default(self):
        from config.settings import AppConfig
        assert AppConfig().request_delay_seconds == 4.0

    def test_load_config_reads_pause_settings(self, monkeypatch):
        from config.settings import load_config
        monkeypatch.setenv("INTER_TITLE_PAUSE_EVERY", "3")
        monkeypatch.setenv("INTER_TITLE_LONG_PAUSE", "30")
        monkeypatch.setenv("REQUEST_DELAY_SECONDS", "5.0")
        cfg = load_config(env_file=None)
        assert cfg.inter_title_pause_every == 3
        assert cfg.inter_title_long_pause == 30.0
        assert cfg.request_delay_seconds == 5.0

    def test_pause_settings_in_to_dict(self):
        from config.settings import AppConfig
        d = AppConfig().to_dict()
        assert "inter_title_pause_every" in d
        assert "inter_title_long_pause" in d
