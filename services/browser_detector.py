"""
Multi-browser detector for Windows.

Detects installed browsers (Brave, Chrome, Edge, Firefox) by checking:
  1. Windows Registry — HKCU / HKLM App Paths
  2. Per-user and system filesystem locations
  3. PATH via shutil.which()
  4. Windows default browser registration

Returns a list of BrowserInfo objects, each describing one detected browser.
The system default browser is flagged.

No browser is launched; this module has no side effects on import.
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class BrowserInfo:
    """Describes one detected browser installation."""
    name: str               # Human-readable: "Brave", "Google Chrome", etc.
    browser_id: str         # Machine key: "brave", "chrome", "edge", "firefox"
    executable: Path
    user_data_dir: Optional[Path] = None
    detection_method: str = ""
    is_default: bool = False
    playwright_engine: str = "chromium"   # "chromium" or "firefox"
    supports_persistent_context: bool = True  # Chromium-based = True

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "browser_id": self.browser_id,
            "executable": str(self.executable),
            "user_data_dir": str(self.user_data_dir) if self.user_data_dir else None,
            "detection_method": self.detection_method,
            "is_default": self.is_default,
            "playwright_engine": self.playwright_engine,
            "supports_persistent_context": self.supports_persistent_context,
        }


# ---------------------------------------------------------------------------
# Registry helper
# ---------------------------------------------------------------------------

def _reg_get(hive: int, subkey: str, value: str = "") -> Optional[str]:
    try:
        import winreg
        with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, value)
            return str(val).strip() if val else None
    except Exception:
        return None


def _default_browser_prog_id() -> Optional[str]:
    """Return the ProgId of the Windows default browser, or None."""
    try:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            val = _reg_get(
                hive,
                r"SOFTWARE\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
                "ProgId",
            )
            if val:
                return val
        return None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Per-browser detection specs
# ---------------------------------------------------------------------------

@dataclass
class _BrowserSpec:
    name: str
    browser_id: str
    playwright_engine: str
    supports_persistent_context: bool
    reg_app_path_key: str                        # e.g. "chrome.exe"
    extra_reg_keys: list[tuple[int, str, str]] = field(default_factory=list)
    fs_paths_envs: list[tuple[str, str]] = field(default_factory=list)
    path_names: list[str] = field(default_factory=list)
    user_data_subpath: Optional[str] = None      # relative to %LOCALAPPDATA% or similar
    default_prog_ids: list[str] = field(default_factory=list)


def _browser_specs() -> list[_BrowserSpec]:
    try:
        import winreg
        HKCU = winreg.HKEY_CURRENT_USER
        HKLM = winreg.HKEY_LOCAL_MACHINE
    except ImportError:
        HKCU = HKLM = 0

    local = os.environ.get("LOCALAPPDATA", "")
    pf    = os.environ.get("PROGRAMFILES", "C:\\Program Files")
    pf86  = os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")

    return [
        _BrowserSpec(
            name="Brave",
            browser_id="brave",
            playwright_engine="chromium",
            supports_persistent_context=True,
            reg_app_path_key="brave.exe",
            extra_reg_keys=[
                (HKCU, r"SOFTWARE\BraveSoftware\Brave-Browser", ""),
                (HKLM, r"SOFTWARE\WOW6432Node\BraveSoftware\Brave-Browser", ""),
            ],
            fs_paths_envs=[
                ("LOCALAPPDATA", r"BraveSoftware\Brave-Browser\Application\brave.exe"),
                ("PROGRAMFILES", r"BraveSoftware\Brave-Browser\Application\brave.exe"),
                ("PROGRAMFILES(X86)", r"BraveSoftware\Brave-Browser\Application\brave.exe"),
            ],
            path_names=["brave", "brave.exe", "brave-browser"],
            user_data_subpath=r"BraveSoftware\Brave-Browser\User Data",
            default_prog_ids=["BraveHTML", "BraveSSL"],
        ),
        _BrowserSpec(
            name="Google Chrome",
            browser_id="chrome",
            playwright_engine="chromium",
            supports_persistent_context=True,
            reg_app_path_key="chrome.exe",
            extra_reg_keys=[
                (HKCU, r"SOFTWARE\Google\Chrome\BLBeacon", ""),
                (HKLM, r"SOFTWARE\WOW6432Node\Google\Chrome", ""),
            ],
            fs_paths_envs=[
                ("LOCALAPPDATA", r"Google\Chrome\Application\chrome.exe"),
                ("PROGRAMFILES", r"Google\Chrome\Application\chrome.exe"),
                ("PROGRAMFILES(X86)", r"Google\Chrome\Application\chrome.exe"),
            ],
            path_names=["chrome", "chrome.exe", "google-chrome"],
            user_data_subpath=r"Google\Chrome\User Data",
            default_prog_ids=["ChromeHTML", "ChromeSSL", "MSEdgeHTM"],
        ),
        _BrowserSpec(
            name="Microsoft Edge",
            browser_id="edge",
            playwright_engine="chromium",
            supports_persistent_context=True,
            reg_app_path_key="msedge.exe",
            extra_reg_keys=[
                (HKLM, r"SOFTWARE\Microsoft\Edge", ""),
                (HKLM, r"SOFTWARE\WOW6432Node\Microsoft\Edge", ""),
            ],
            fs_paths_envs=[
                ("PROGRAMFILES", r"Microsoft\Edge\Application\msedge.exe"),
                ("PROGRAMFILES(X86)", r"Microsoft\Edge\Application\msedge.exe"),
                ("LOCALAPPDATA", r"Microsoft\Edge\Application\msedge.exe"),
            ],
            path_names=["msedge", "msedge.exe", "microsoft-edge"],
            user_data_subpath=r"Microsoft\Edge\User Data",
            default_prog_ids=["MSEdgeHTM", "MSEdgeBHTML", "AppXq0fevzme2pys62n3e0fbqa7peapykr8v"],
        ),
        _BrowserSpec(
            name="Firefox",
            browser_id="firefox",
            playwright_engine="firefox",
            supports_persistent_context=False,  # Firefox uses --profile flag, not persistent context
            reg_app_path_key="firefox.exe",
            extra_reg_keys=[
                (HKLM, r"SOFTWARE\Mozilla\Mozilla Firefox", "CurrentVersion"),
                (HKCU, r"SOFTWARE\Mozilla\Mozilla Firefox", "CurrentVersion"),
            ],
            fs_paths_envs=[
                ("PROGRAMFILES", r"Mozilla Firefox\firefox.exe"),
                ("PROGRAMFILES(X86)", r"Mozilla Firefox\firefox.exe"),
                ("LOCALAPPDATA", r"Mozilla Firefox\firefox.exe"),
            ],
            path_names=["firefox", "firefox.exe"],
            user_data_subpath=None,  # Firefox profiles use a separate ini system
            default_prog_ids=["FirefoxHTML", "FirefoxHTM", "FirefoxURL"],
        ),
    ]


# ---------------------------------------------------------------------------
# Detection per browser
# ---------------------------------------------------------------------------

def _detect_one(spec: _BrowserSpec, default_prog_id: Optional[str]) -> Optional[BrowserInfo]:
    """Return a BrowserInfo for spec if the browser is found, else None."""
    try:
        import winreg
        HKCU = winreg.HKEY_CURRENT_USER
        HKLM = winreg.HKEY_LOCAL_MACHINE
    except ImportError:
        HKCU = HKLM = 0

    exe: Optional[Path] = None
    method = ""

    # 1. App Paths registry (most reliable)
    for hive, hive_name in [(HKCU, "HKCU"), (HKLM, "HKLM")]:
        raw = _reg_get(
            hive,
            fr"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{spec.reg_app_path_key}",
            "",
        )
        if raw:
            p = Path(raw.strip().strip('"'))
            if p.exists():
                exe = p
                method = f"Registry {hive_name}\\App Paths"
                break

    # 2. Extra registry keys (may contain InstallLocation or version)
    if not exe:
        for (hive, subkey, value) in spec.extra_reg_keys:
            raw = _reg_get(hive, subkey, value)
            if raw:
                # Could be path or version — try to build path
                candidate = Path(raw.strip().strip('"'))
                if candidate.suffix.lower() == ".exe" and candidate.exists():
                    exe = candidate
                    method = f"Registry {subkey}"
                    break

    # 3. Filesystem locations
    if not exe:
        for env_var, rel_path in spec.fs_paths_envs:
            base = os.environ.get(env_var, "")
            if base:
                candidate = Path(base) / rel_path
                if candidate.exists():
                    exe = candidate
                    method = f"%{env_var}%\\{rel_path}"
                    break

    # 4. PATH
    if not exe:
        for pname in spec.path_names:
            found = shutil.which(pname)
            if found:
                p = Path(found)
                if p.exists():
                    exe = p
                    method = f"PATH ({pname})"
                    break

    if not exe:
        return None

    # Resolve user-data directory
    user_data: Optional[Path] = None
    if spec.user_data_subpath:
        base = os.environ.get("LOCALAPPDATA", "")
        if base:
            ud = Path(base) / spec.user_data_subpath
            if ud.exists():
                user_data = ud

    is_default = bool(
        default_prog_id and any(
            default_prog_id.lower().startswith(pid.lower())
            for pid in spec.default_prog_ids
        )
    )

    logger.info("Detected %s: %s (method: %s)", spec.name, exe, method)

    return BrowserInfo(
        name=spec.name,
        browser_id=spec.browser_id,
        executable=exe,
        user_data_dir=user_data,
        detection_method=method,
        is_default=is_default,
        playwright_engine=spec.playwright_engine,
        supports_persistent_context=spec.supports_persistent_context,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect_browsers() -> list[BrowserInfo]:
    """
    Detect all installed browsers on Windows.

    Returns a list of BrowserInfo objects, sorted so the system default
    browser appears first (if detected), followed by others.
    Returns an empty list if no supported browsers are found.
    """
    default_prog_id = _default_browser_prog_id()
    logger.debug("Default browser ProgId: %s", default_prog_id)

    results: list[BrowserInfo] = []
    for spec in _browser_specs():
        info = _detect_one(spec, default_prog_id)
        if info:
            results.append(info)

    # Sort: default first, then alphabetical by name
    results.sort(key=lambda b: (not b.is_default, b.name))
    return results


def get_browser_by_id(browser_id: str) -> Optional[BrowserInfo]:
    """Return the first detected browser matching browser_id, or None."""
    for b in detect_browsers():
        if b.browser_id == browser_id:
            return b
    return None


def detect_default_browser() -> Optional[BrowserInfo]:
    """Return the system default browser, or the first detected, or None."""
    browsers = detect_browsers()
    for b in browsers:
        if b.is_default:
            return b
    return browsers[0] if browsers else None
