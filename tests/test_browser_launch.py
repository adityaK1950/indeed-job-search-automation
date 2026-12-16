from pathlib import Path
from types import SimpleNamespace

from playwright import sync_api

from config.settings import AppConfig
from services.browser_detector import BrowserInfo


def test_selected_browser_uses_an_isolated_profile(monkeypatch, tmp_path):
    import main as app_main
    import services.browser_detector as detector

    executable = tmp_path / "chrome.exe"
    executable.write_text("", encoding="utf-8")
    existing_profile = tmp_path / "user-profile"
    existing_profile.mkdir()
    marker = existing_profile / "keep.txt"
    marker.write_text("untouched", encoding="utf-8")
    browser = BrowserInfo(
        name="Google Chrome",
        browser_id="chrome",
        executable=executable,
        user_data_dir=existing_profile,
        detection_method="test",
        playwright_engine="chromium",
        supports_persistent_context=True,
    )
    monkeypatch.setattr(detector, "get_browser_by_id", lambda browser_id: browser)
    monkeypatch.setattr(app_main, "_APP_DATA_DIR", tmp_path / "app-data")

    class FakeContext:
        pages = []
        browser = None

        def new_page(self):
            return object()

        def close(self):
            pass

    launched = {}

    class FakeEngine:
        def launch_persistent_context(self, **kwargs):
            launched.update(kwargs)
            return FakeContext()

    playwright = SimpleNamespace(chromium=FakeEngine(), stop=lambda: None)
    monkeypatch.setattr(
        sync_api,
        "sync_playwright",
        lambda: SimpleNamespace(start=lambda: playwright),
    )

    playwright_instance, context, _page, attached = app_main._launch_browser_session(
        AppConfig(browser_engine="chrome")
    )
    assert attached is False
    app_main._close_browser_session(playwright_instance, context)

    assert Path(launched["executable_path"]) == executable.resolve()
    assert Path(launched["user_data_dir"]) == (
        tmp_path / "app-data" / "browser_profiles" / "chrome"
    )
    assert Path(launched["user_data_dir"]) != existing_profile
    assert marker.read_text(encoding="utf-8") == "untouched"
    assert "args" not in launched
    assert "ignore_default_args" not in launched


def test_default_browser_does_not_silently_fall_back(monkeypatch):
    import main as app_main
    import services.browser_detector as detector

    detected = BrowserInfo(
        name="Chrome",
        browser_id="chrome",
        executable=Path("chrome.exe"),
        detection_method="test",
        is_default=False,
    )
    monkeypatch.setattr(detector, "detect_browsers", lambda: [detected])

    try:
        app_main._launch_browser_session(AppConfig(browser_engine="chromium"))
    except RuntimeError as exc:
        assert "Windows default browser could not be detected" in str(exc)
    else:
        raise AssertionError("Expected missing default browser to fail")


def test_brave_session_attaches_without_launching_another_browser(monkeypatch):
    import main as app_main
    import services.brave_cdp as brave_cdp

    session = SimpleNamespace(
        playwright=object(),
        context=object(),
        page=SimpleNamespace(url="https://in.indeed.com/"),
    )
    monkeypatch.setattr(
        brave_cdp,
        "connect_to_running_brave",
        lambda endpoint: session,
    )

    assert app_main._launch_browser_session(
        AppConfig(browser_engine="brave")
    ) == (session.playwright, session.context, session.page, True)


def test_attached_cleanup_disconnects_without_closing_user_browser():
    import main as app_main

    calls = []

    class Context:
        def close(self):
            calls.append("context.close")

    class Playwright:
        def stop(self):
            calls.append("playwright.stop")

    app_main._close_browser_session(Playwright(), Context(), attached=True)
    assert calls == ["playwright.stop"]
