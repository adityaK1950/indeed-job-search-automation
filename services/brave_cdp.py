"""Attach Playwright to an explicitly remote-debuggable local Brave session."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit


_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass
class AttachedBraveSession:
    playwright: object
    browser: object
    context: object
    page: object


def validate_cdp_endpoint(endpoint: str) -> str:
    try:
        parsed = urlsplit(endpoint.strip())
        port = parsed.port
    except ValueError as exc:
        raise ValueError(
            "BRAVE_CDP_ENDPOINT must be a local HTTP endpoint such as "
            "http://127.0.0.1:9222. Remote debugging endpoints are not accepted."
        ) from exc
    if (
        parsed.scheme != "http"
        or parsed.hostname not in _LOOPBACK_HOSTS
        or port is None
        or port < 1
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "BRAVE_CDP_ENDPOINT must be a local HTTP endpoint such as "
            "http://127.0.0.1:9222. Remote debugging endpoints are not accepted."
        )
    host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    return f"http://{host}:{port}"


def _is_indeed_url(url: str) -> bool:
    hostname = (urlsplit(url).hostname or "").lower()
    return hostname == "indeed.com" or hostname.endswith(".indeed.com")


def connect_to_running_brave(
    endpoint: str,
    playwright_factory=None,
    timeout_ms: int = 20_000,
) -> AttachedBraveSession:
    """Connect to a running Brave CDP endpoint and find an existing Indeed tab.

    The returned browser/context are user-owned. Callers must disconnect
    Playwright without closing the browser or context.
    """
    endpoint = validate_cdp_endpoint(endpoint)
    if playwright_factory is None:
        from playwright.sync_api import sync_playwright

        playwright_factory = sync_playwright

    playwright = playwright_factory().start()
    try:
        browser = playwright.chromium.connect_over_cdp(
            endpoint,
            timeout=timeout_ms,
        )
        contexts = browser.contexts
        if not contexts:
            raise RuntimeError(
                "Brave is connected, but it has no accessible browser context."
            )

        pages = [page for context in contexts for page in context.pages]
        indeed_page = next(
            (page for page in pages if _is_indeed_url(page.url)),
            None,
        )
        if indeed_page is None:
            raise RuntimeError(
                "Connected to Brave, but no Indeed tab is open. Open Indeed "
                "manually in that Brave window, then start again."
            )

        return AttachedBraveSession(
            playwright=playwright,
            browser=browser,
            context=indeed_page.context,
            page=indeed_page,
        )
    except Exception as exc:
        try:
            playwright.stop()
        except Exception:
            pass
        if isinstance(exc, RuntimeError) and str(exc).startswith(
            ("Brave is connected", "Connected to Brave")
        ):
            raise
        raise RuntimeError(
            f"Could not connect to Brave at {endpoint}. Start Brave with remote "
            "debugging enabled on this loopback address, keep it running, and "
            "ensure an Indeed tab is already open. No separate browser was launched."
        ) from exc
