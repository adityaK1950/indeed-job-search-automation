from types import SimpleNamespace

import pytest

from services.brave_cdp import connect_to_running_brave, validate_cdp_endpoint


@pytest.mark.parametrize(
    ("endpoint", "expected"),
    [
        ("http://127.0.0.1:9222", "http://127.0.0.1:9222"),
        ("http://localhost:9222/", "http://localhost:9222"),
        ("http://[::1]:9222", "http://[::1]:9222"),
    ],
)
def test_validate_cdp_endpoint_accepts_loopback_only(endpoint, expected):
    assert validate_cdp_endpoint(endpoint) == expected


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://127.0.0.1:9222",
        "http://192.168.1.10:9222",
        "http://user:pass@127.0.0.1:9222",
        "http://127.0.0.1:invalid",
        "http://127.0.0.1:0",
        "http://127.0.0.1:9222/json",
    ],
)
def test_validate_cdp_endpoint_rejects_non_local_or_invalid_values(endpoint):
    with pytest.raises(ValueError, match="Remote debugging endpoints are not accepted"):
        validate_cdp_endpoint(endpoint)


class FakePage:
    def __init__(self, url, context):
        self.url = url
        self.context = context


class FakeContext:
    def __init__(self, pages):
        self.pages = pages


class FakeBrowser:
    def __init__(self, contexts):
        self.contexts = contexts


class FakePlaywright:
    def __init__(self, browser):
        self.chromium = SimpleNamespace(connect_over_cdp=self._connect)
        self.browser = browser
        self.connected_to = None
        self.stopped = False

    def _connect(self, endpoint, timeout):
        self.connected_to = (endpoint, timeout)
        return self.browser

    def stop(self):
        self.stopped = True


class FakePlaywrightFactory:
    def __init__(self, playwright):
        self.playwright = playwright

    def start(self):
        return self.playwright


def test_connects_and_selects_existing_indeed_tab():
    unrelated_context = FakeContext([FakePage("https://example.com", None)])
    indeed_context = FakeContext([])
    indeed_page = FakePage("https://in.indeed.com/", indeed_context)
    indeed_context.pages.append(indeed_page)
    browser = FakeBrowser([unrelated_context, indeed_context])
    playwright = FakePlaywright(browser)

    attached = connect_to_running_brave(
        "http://127.0.0.1:9222",
        playwright_factory=lambda: FakePlaywrightFactory(playwright),
    )

    assert attached.playwright is playwright
    assert attached.browser is browser
    assert attached.context is indeed_context
    assert attached.page is indeed_page
    assert playwright.connected_to == ("http://127.0.0.1:9222", 20_000)


def test_no_indeed_tab_disconnects_without_creating_a_tab():
    context = FakeContext([FakePage("https://example.com", None)])
    browser = FakeBrowser([context])
    playwright = FakePlaywright(browser)

    with pytest.raises(RuntimeError, match="no Indeed tab is open"):
        connect_to_running_brave(
            "http://127.0.0.1:9222",
            playwright_factory=lambda: FakePlaywrightFactory(playwright),
        )

    assert len(context.pages) == 1
    assert playwright.stopped


def test_connection_error_has_actionable_message_and_disconnects():
    playwright = FakePlaywright(FakeBrowser([]))

    def fail_connection(endpoint, timeout):
        raise OSError("connection refused")

    playwright.chromium.connect_over_cdp = fail_connection

    with pytest.raises(RuntimeError, match="No separate browser was launched"):
        connect_to_running_brave(
            "http://127.0.0.1:9222",
            playwright_factory=lambda: FakePlaywrightFactory(playwright),
        )

    assert playwright.stopped
