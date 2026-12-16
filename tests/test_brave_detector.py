"""
Unit tests for services/brave_detector.py.

Tests cover:
- Auto-detection from registry (mocked)
- Auto-detection from filesystem (temp dirs)
- exe_override and user_data_override paths
- BraveNotFoundError message and report
- Profile locking detection
- BraveInstall.warn_if_locked()
- list_detection_candidates() returns something
- No side effects: nothing is launched, no profile is modified
"""

from __future__ import annotations

import os
import sys
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from services.brave_detector import (
    BraveNotFoundError,
    BraveInstall,
    detect_brave,
    list_detection_candidates,
    _filesystem_candidates,
    _detect_user_data_dir,
)


# ─────────────────────────────────────────────────────────────────────────────
# BraveNotFoundError
# ─────────────────────────────────────────────────────────────────────────────

class TestBraveNotFoundError:
    def test_includes_checked_locations(self):
        exc = BraveNotFoundError(["path/a", "path/b"])
        report = exc.detection_report()
        assert "path/a" in report
        assert "path/b" in report

    def test_str_message_contains_env_hint(self):
        exc = BraveNotFoundError(["path/a"])
        assert "BRAVE_EXECUTABLE_PATH" in str(exc)

    def test_empty_locations_does_not_crash(self):
        exc = BraveNotFoundError([])
        assert exc.detection_report() is not None


# ─────────────────────────────────────────────────────────────────────────────
# BraveInstall
# ─────────────────────────────────────────────────────────────────────────────

class TestBraveInstall:
    def test_profile_not_locked_when_no_lock_files(self, tmp_path):
        user_data = tmp_path / "User Data"
        user_data.mkdir(parents=True)
        (user_data / "Default").mkdir()
        install = BraveInstall(
            executable=tmp_path / "brave.exe",
            user_data_dir=user_data,
            profile_directory="Default",
        )
        assert install.is_profile_locked() is False

    def test_profile_locked_via_singleton_lock(self, tmp_path):
        user_data = tmp_path / "User Data"
        (user_data / "Default").mkdir(parents=True)
        (user_data / "SingletonLock").write_text("lock")
        install = BraveInstall(
            executable=tmp_path / "brave.exe",
            user_data_dir=user_data,
            profile_directory="Default",
        )
        assert install.is_profile_locked() is True

    def test_profile_locked_via_lockfile(self, tmp_path):
        user_data = tmp_path / "User Data"
        (user_data / "Default").mkdir(parents=True)
        (user_data / "Default" / "lockfile").write_text("lock")
        install = BraveInstall(
            executable=tmp_path / "brave.exe",
            user_data_dir=user_data,
            profile_directory="Default",
        )
        assert install.is_profile_locked() is True

    def test_warn_if_locked_returns_true_when_locked(self, tmp_path):
        user_data = tmp_path / "User Data"
        (user_data / "Default").mkdir(parents=True)
        (user_data / "SingletonLock").write_text("lock")
        install = BraveInstall(
            executable=tmp_path / "brave.exe",
            user_data_dir=user_data,
            profile_directory="Default",
        )
        assert install.warn_if_locked() is True

    def test_warn_if_locked_returns_false_when_unlocked(self, tmp_path):
        user_data = tmp_path / "User Data"
        (user_data / "Default").mkdir(parents=True)
        install = BraveInstall(
            executable=tmp_path / "brave.exe",
            user_data_dir=user_data,
            profile_directory="Default",
        )
        assert install.warn_if_locked() is False


# ─────────────────────────────────────────────────────────────────────────────
# detect_brave — exe_override
# ─────────────────────────────────────────────────────────────────────────────

class TestDetectBraveExeOverride:
    def test_valid_override_is_accepted(self, tmp_path):
        exe = tmp_path / "brave.exe"
        exe.write_bytes(b"fake")
        ud = tmp_path / "User Data"
        ud.mkdir()
        result = detect_brave(exe_override=str(exe), user_data_override=str(ud))
        assert result.executable == exe

    def test_nonexistent_override_raises(self, tmp_path):
        with pytest.raises(BraveNotFoundError):
            detect_brave(exe_override=str(tmp_path / "nonexistent.exe"))

    def test_user_data_override_accepted(self, tmp_path):
        exe = tmp_path / "brave.exe"
        exe.write_bytes(b"fake")
        ud = tmp_path / "User Data"
        ud.mkdir()
        result = detect_brave(exe_override=str(exe), user_data_override=str(ud))
        assert result.user_data_dir == ud

    def test_profile_directory_set(self, tmp_path):
        exe = tmp_path / "brave.exe"
        exe.write_bytes(b"fake")
        ud = tmp_path / "User Data"
        ud.mkdir()
        result = detect_brave(
            exe_override=str(exe),
            user_data_override=str(ud),
            profile_directory="Profile 2",
        )
        assert result.profile_directory == "Profile 2"


# ─────────────────────────────────────────────────────────────────────────────
# detect_brave — filesystem detection
# ─────────────────────────────────────────────────────────────────────────────

class TestDetectBraveFilesystem:
    def test_detects_from_localappdata(self, tmp_path, monkeypatch):
        """
        When brave.exe exists under %LOCALAPPDATA%\\BraveSoftware\\...,
        detect_brave must find it without any registry or override.
        """
        # Construct the expected path
        app_dir = tmp_path / "BraveSoftware" / "Brave-Browser" / "Application"
        app_dir.mkdir(parents=True)
        exe = app_dir / "brave.exe"
        exe.write_bytes(b"fake")

        # Also create a user-data dir so detect_user_data_dir succeeds
        ud = tmp_path / "BraveSoftware" / "Brave-Browser" / "User Data"
        ud.mkdir(parents=True)

        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        # Disable registry detection so only filesystem is checked
        with patch("services.brave_detector._registry_candidates", return_value=[]):
            result = detect_brave()

        assert result.executable == exe

    def test_raises_when_nothing_found(self, tmp_path, monkeypatch):
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        monkeypatch.setenv("PROGRAMFILES", str(tmp_path))
        monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path))
        monkeypatch.setenv("ProgramW6432", str(tmp_path))
        monkeypatch.setenv("APPDATA", str(tmp_path))
        with patch("services.brave_detector._registry_candidates", return_value=[]):
            with patch("shutil.which", return_value=None):
                with pytest.raises(BraveNotFoundError) as exc_info:
                    detect_brave()
        assert len(exc_info.value.checked_locations) > 0


# ─────────────────────────────────────────────────────────────────────────────
# detect_brave — registry detection (mocked)
# ─────────────────────────────────────────────────────────────────────────────

class TestDetectBraveRegistry:
    def test_registry_candidate_used_when_valid(self, tmp_path):
        """When registry returns a valid path, it should be used."""
        exe = tmp_path / "brave.exe"
        exe.write_bytes(b"fake")
        ud = tmp_path / "User Data"
        ud.mkdir()

        with patch(
            "services.brave_detector._registry_candidates",
            return_value=[(str(exe), "HKCU Registry test")],
        ):
            result = detect_brave()

        assert result.executable == exe

    def test_registry_candidate_skipped_when_path_missing(self, tmp_path, monkeypatch):
        """A registry entry pointing to a nonexistent path is skipped."""
        # Point to a path that does not exist
        ghost_exe = tmp_path / "ghost" / "brave.exe"

        # But put a real one in LOCALAPPDATA so detection falls through
        app_dir = tmp_path / "BraveSoftware" / "Brave-Browser" / "Application"
        app_dir.mkdir(parents=True)
        real_exe = app_dir / "brave.exe"
        real_exe.write_bytes(b"fake")
        ud = tmp_path / "BraveSoftware" / "Brave-Browser" / "User Data"
        ud.mkdir(parents=True)

        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

        with patch(
            "services.brave_detector._registry_candidates",
            return_value=[(str(ghost_exe), "fake registry")],
        ):
            # Detection should fall through to filesystem
            result = detect_brave()

        assert result.executable == real_exe


# ─────────────────────────────────────────────────────────────────────────────
# _detect_user_data_dir
# ─────────────────────────────────────────────────────────────────────────────

class TestDetectUserDataDir:
    def test_finds_sibling_user_data(self, tmp_path, monkeypatch):
        """User Data next to Application dir should be found."""
        # Point LOCALAPPDATA away so the standard-path check doesn't fire first
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_localappdata"))
        monkeypatch.setenv("APPDATA", str(tmp_path / "empty_appdata"))
        app_dir = tmp_path / "Brave-Browser" / "Application"
        app_dir.mkdir(parents=True)
        ud = tmp_path / "Brave-Browser" / "User Data"
        ud.mkdir()
        exe = app_dir / "brave.exe"
        result = _detect_user_data_dir(exe)
        assert result == ud

    def test_finds_localappdata_path(self, tmp_path, monkeypatch):
        ud = tmp_path / "BraveSoftware" / "Brave-Browser" / "User Data"
        ud.mkdir(parents=True)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        exe = tmp_path / "brave.exe"
        result = _detect_user_data_dir(exe)
        assert result == ud

    def test_returns_none_when_not_found(self, tmp_path, monkeypatch):
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        monkeypatch.setenv("APPDATA", str(tmp_path))
        exe = tmp_path / "brave.exe"
        result = _detect_user_data_dir(exe)
        assert result is None


# ─────────────────────────────────────────────────────────────────────────────
# list_detection_candidates
# ─────────────────────────────────────────────────────────────────────────────

class TestListDetectionCandidates:
    def test_returns_a_list(self):
        candidates = list_detection_candidates()
        assert isinstance(candidates, list)

    def test_each_candidate_has_required_keys(self):
        candidates = list_detection_candidates()
        for c in candidates:
            assert "path" in c
            assert "method" in c
            assert "exists" in c

    def test_no_duplicates(self):
        candidates = list_detection_candidates()
        paths = [c["path"].lower() for c in candidates]
        assert len(paths) == len(set(paths)), "Duplicate paths in candidate list"

    def test_known_path_found_as_existing(self):
        """The path we confirmed in the actual machine should appear as exists=True."""
        expected = r"C:\Users\adity\AppData\Local\BraveSoftware\Brave-Browser\Application\brave.exe"
        candidates = list_detection_candidates()
        matches = [c for c in candidates if c["path"].lower() == expected.lower()]
        # Only assert if running on the machine where Brave is installed
        if matches:
            assert matches[0]["exists"] is True


# ─────────────────────────────────────────────────────────────────────────────
# BrowserSession — brave engine configuration
# ─────────────────────────────────────────────────────────────────────────────

class TestBrowserSessionBraveConfig:
    def test_brave_engine_stored(self):
        from browser_assistant import BrowserSession

        session = BrowserSession(
            "https://in.indeed.com/",
            headless=True,
            engine="brave",
            cdp_endpoint="http://127.0.0.1:9333",
        )
        assert session._engine == "brave"
        assert session._cdp_endpoint == "http://127.0.0.1:9333"

    def test_chromium_engine_stored(self):
        from browser_assistant import BrowserSession
        session = BrowserSession("https://in.indeed.com/", headless=True, engine="chromium")
        assert session._engine == "chromium"

    def test_is_alive_false_before_launch(self):
        from browser_assistant import BrowserSession
        session = BrowserSession("https://in.indeed.com/", headless=True, engine="brave")
        assert session.is_alive() is False

    def test_close_safe_before_launch(self):
        from browser_assistant import BrowserSession
        session = BrowserSession("https://in.indeed.com/", headless=True, engine="brave")
        session.close()  # must not raise

    def test_brave_launch_attaches_to_existing_session(self, monkeypatch):
        from browser_assistant import BrowserSession
        from types import SimpleNamespace
        import services.brave_cdp as brave_cdp

        calls = []
        attached_session = SimpleNamespace(
            playwright=object(),
            browser=object(),
            context=object(),
            page=SimpleNamespace(url="https://in.indeed.com/"),
        )
        monkeypatch.setattr(
            brave_cdp,
            "connect_to_running_brave",
            lambda endpoint, playwright_factory: (
                calls.append((endpoint, playwright_factory)) or attached_session
            ),
        )
        browser_session = BrowserSession(
            "https://in.indeed.com/",
            headless=True,
            engine="brave",
            cdp_endpoint="http://127.0.0.1:9333",
        )
        assert browser_session.launch() is True
        assert calls[0][0] == "http://127.0.0.1:9333"
        assert browser_session._page is attached_session.page
        assert browser_session._attached is True

    def test_brave_connection_failure_does_not_launch_fallback(self, monkeypatch):
        from browser_assistant import BrowserSession
        import services.brave_cdp as brave_cdp

        monkeypatch.setattr(
            brave_cdp,
            "connect_to_running_brave",
            lambda *args, **kwargs: (_ for _ in ()).throw(
                RuntimeError("no debugger endpoint")
            ),
        )
        browser_session = BrowserSession(
            "https://in.indeed.com/",
            headless=True,
            engine="brave",
        )
        monkeypatch.setattr(
            browser_session,
            "_launch_chromium",
            lambda *_: pytest.fail("must not launch a fallback browser"),
        )
        assert browser_session.launch() is False


# ─────────────────────────────────────────────────────────────────────────────
# Config — new Brave fields
# ─────────────────────────────────────────────────────────────────────────────

class TestBraveConfig:
    def test_brave_executable_path_default_empty(self):
        from config.settings import AppConfig
        assert AppConfig().brave_executable_path == ""

    def test_brave_user_data_dir_default_empty(self):
        from config.settings import AppConfig
        assert AppConfig().brave_user_data_dir == ""

    def test_brave_profile_directory_default(self):
        from config.settings import AppConfig
        assert AppConfig().brave_profile_directory == "Default"

    def test_brave_fields_in_to_dict(self):
        from config.settings import AppConfig
        d = AppConfig().to_dict()
        assert "brave_executable_path" in d
        assert "brave_user_data_dir" in d
        assert "brave_profile_directory" in d

    def test_load_config_reads_brave_env(self, monkeypatch):
        from config.settings import load_config
        monkeypatch.setenv("BRAVE_EXECUTABLE_PATH", r"C:\fake\brave.exe")
        monkeypatch.setenv("BRAVE_USER_DATA_DIR", r"C:\fake\User Data")
        monkeypatch.setenv("BRAVE_PROFILE_DIRECTORY", "Profile 2")
        monkeypatch.setenv("BROWSER_ENGINE", "brave")
        cfg = load_config(env_file=None)
        assert cfg.brave_executable_path == r"C:\fake\brave.exe"
        assert cfg.brave_user_data_dir == r"C:\fake\User Data"
        assert cfg.brave_profile_directory == "Profile 2"
        assert cfg.browser_engine == "brave"
