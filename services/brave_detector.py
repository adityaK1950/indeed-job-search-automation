"""
Brave browser auto-detection for Windows.

Locates the brave.exe executable and the user-data directory by checking:
  1. Windows Registry — HKCU and HKLM App Paths (most reliable for per-user installs)
  2. Windows Registry — Brave's own uninstall / update keys
  3. Known per-user path under %LOCALAPPDATA%
  4. Known system paths (Program Files, Program Files (x86))
  5. PATH via shutil.which()

Returns the first valid executable found and the matching user-data directory.

This module has no side effects on import and does not launch or modify Brave.

Usage:
    from services.brave_detector import detect_brave, BraveNotFoundError

    try:
        install = detect_brave()
    except BraveNotFoundError as exc:
        print(exc.detection_report())
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exception
# ---------------------------------------------------------------------------


class BraveNotFoundError(Exception):
    """Raised when no Brave executable can be located."""

    def __init__(self, checked_locations: list[str]) -> None:
        self.checked_locations = checked_locations
        super().__init__(self._message())

    def _message(self) -> str:
        return (
            "Brave browser executable not found.\n"
            "Set BRAVE_EXECUTABLE_PATH in .env to the full path of brave.exe.\n"
            + self.detection_report()
        )

    def detection_report(self) -> str:
        lines = ["Locations checked:"]
        for loc in self.checked_locations:
            lines.append(f"  • {loc}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Detection result
# ---------------------------------------------------------------------------


@dataclass
class BraveInstall:
    """Result of a successful Brave detection."""
    executable: Path
    user_data_dir: Path
    profile_directory: str = "Default"
    detection_method: str = ""

    def is_profile_locked(self) -> bool:
        """
        Return True if the target profile appears to be locked by a running
        Brave instance.

        Brave writes a ``SingletonLock`` file in the user-data root when it
        starts, and a ``lockfile`` inside each profile directory.
        Either file present means Brave is running against this profile.
        """
        singleton = self.user_data_dir / "SingletonLock"
        lock = self.user_data_dir / self.profile_directory / "lockfile"
        return singleton.exists() or lock.exists()

    def warn_if_locked(self) -> bool:
        """Log a warning and return True if the profile is locked, False otherwise."""
        if self.is_profile_locked():
            logger.warning(
                "Brave profile appears to be locked — another Brave instance is "
                "likely running with this profile.\n"
                "  Profile : %s/%s\n"
                "  Action  : Close all Brave windows, then run this script again.\n"
                "  Note    : Playwright and Brave cannot share the same profile "
                "simultaneously.",
                self.user_data_dir,
                self.profile_directory,
            )
            return True
        return False


# ---------------------------------------------------------------------------
# Registry helpers (Windows only — safe to call on any OS)
# ---------------------------------------------------------------------------


def _winreg_get(hive_const: int, subkey: str, value_name: str = "") -> Optional[str]:
    """Read a string value from the Windows registry. Returns None on any failure."""
    try:
        import winreg
        with winreg.OpenKey(hive_const, subkey, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return str(val).strip() if val else None
    except Exception:
        return None


def _registry_candidates() -> list[tuple[str, str]]:
    """Return (executable_path, detection_method) pairs found in the registry."""
    try:
        import winreg
    except ImportError:
        return []

    candidates: list[tuple[str, str]] = []

    # 1. HKCU / HKLM App Paths — most reliable for per-user installs
    for hive, hive_name in [
        (winreg.HKEY_CURRENT_USER, "HKCU"),
        (winreg.HKEY_LOCAL_MACHINE, "HKLM"),
    ]:
        key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\brave.exe"
        val = _winreg_get(hive, key, "")
        if val:
            candidates.append((val, f"Registry {hive_name}\\App Paths"))

    # 2. WOW6432Node (32-bit view on 64-bit Windows)
    wow_key = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\brave.exe"
    val = _winreg_get(winreg.HKEY_LOCAL_MACHINE, wow_key, "")
    if val:
        candidates.append((val, "Registry HKLM\\WOW6432Node\\App Paths"))

    # 3. Brave's own uninstall / update keys
    for hive, hive_name in [
        (winreg.HKEY_CURRENT_USER, "HKCU"),
        (winreg.HKEY_LOCAL_MACHINE, "HKLM"),
    ]:
        for subkey in [
            r"SOFTWARE\BraveSoftware\Brave-Browser",
            r"SOFTWARE\WOW6432Node\BraveSoftware\Brave-Browser",
        ]:
            for value in ("InstallLocation", "UninstallString", ""):
                raw = _winreg_get(hive, subkey, value)
                if raw:
                    candidate = _extract_exe_from_raw(raw)
                    if candidate:
                        candidates.append((candidate, f"Registry {hive_name}\\{subkey}"))
                    break

    return candidates


def _extract_exe_from_raw(raw: str) -> Optional[str]:
    """Extract a usable brave.exe path from a raw registry string."""
    import shlex
    raw = raw.strip().strip('"')
    if raw.lower().endswith("brave.exe"):
        return raw
    try:
        parts = shlex.split(raw.replace("\\", "/"))
        for part in parts:
            if part.lower().endswith("brave.exe"):
                return part.replace("/", "\\")
    except Exception:
        pass
    candidate = str(Path(raw) / "brave.exe")
    return candidate if Path(candidate).exists() else None


# ---------------------------------------------------------------------------
# Filesystem candidates
# ---------------------------------------------------------------------------


def _filesystem_candidates() -> list[tuple[str, str]]:
    """Return (path, method) pairs from known filesystem locations."""
    candidates: list[tuple[str, str]] = []

    # Per-user LOCALAPPDATA (most common for Brave)
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        p = Path(local_app) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"
        candidates.append((str(p), "%LOCALAPPDATA%\\BraveSoftware\\Brave-Browser\\Application"))

    # APPDATA roaming
    app_data = os.environ.get("APPDATA", "")
    if app_data:
        p = Path(app_data) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"
        candidates.append((str(p), "%APPDATA%\\BraveSoftware\\Brave-Browser\\Application"))

    # Program Files (system-wide install)
    for pf_env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "ProgramW6432"):
        pf = os.environ.get(pf_env, "")
        if pf:
            p = Path(pf) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"
            candidates.append((str(p), f"%{pf_env}%\\BraveSoftware\\Brave-Browser\\Application"))

    # Hard-coded fallbacks
    for fb in [
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"D:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    ]:
        candidates.append((fb, f"Hard-coded fallback"))

    # PATH
    which = shutil.which("brave") or shutil.which("brave.exe") or shutil.which("brave-browser")
    if which:
        candidates.append((which, "PATH (shutil.which)"))

    return candidates


# ---------------------------------------------------------------------------
# User-data directory detection
# ---------------------------------------------------------------------------


def _detect_user_data_dir(exe_path: Path) -> Optional[Path]:
    """
    Given the detected executable path, derive the most likely user-data dir.

    Strategy (in order):
    1. Standard per-user location under %LOCALAPPDATA%.
    2. Walk up from the executable looking for a sibling "User Data" directory.
    3. APPDATA fallback.
    """
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        standard = Path(local_app) / "BraveSoftware" / "Brave-Browser" / "User Data"
        if standard.exists():
            return standard

    # Walk up from exe — exe is at .../Brave-Browser/Application/brave.exe
    # so User Data is at .../Brave-Browser/User Data
    for parent in exe_path.parents:
        candidate = parent / "User Data"
        if candidate.exists():
            return candidate

    # APPDATA fallback
    app_data = os.environ.get("APPDATA", "")
    if app_data:
        fb = Path(app_data) / "BraveSoftware" / "Brave-Browser" / "User Data"
        if fb.exists():
            return fb

    return None


# ---------------------------------------------------------------------------
# Core detection logic
# ---------------------------------------------------------------------------


def _find_executable(checked: list[str]) -> tuple[Path, str]:
    """
    Try all detection sources in order.

    Returns (executable_path, detection_method) for the first valid brave.exe.
    Appends every checked location to ``checked`` for error reporting.
    Raises BraveNotFoundError if nothing is found.
    """
    all_candidates: list[tuple[str, str]] = (
        _registry_candidates() + _filesystem_candidates()
    )

    # Deduplicate while preserving order
    seen: set[str] = set()
    for raw_path, method in all_candidates:
        norm = raw_path.strip().strip('"')
        if norm.lower() in seen:
            continue
        seen.add(norm.lower())
        checked.append(f"{norm}  [{method}]")

        p = Path(norm)
        if p.exists() and p.is_file():
            logger.info("Found Brave via %s: %s", method, p)
            return p, method

    raise BraveNotFoundError(checked)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def detect_brave(
    profile_directory: str = "Default",
    exe_override: Optional[str] = None,
    user_data_override: Optional[str] = None,
) -> BraveInstall:
    """
    Locate Brave and its user-data directory.

    Parameters
    ----------
    profile_directory:
        Which profile sub-folder to use (default: ``Default``).
    exe_override:
        If set, skip detection and use this path as the executable.
        Raises BraveNotFoundError if the path does not exist.
    user_data_override:
        If set, skip detection and use this as the user-data directory.

    Returns
    -------
    BraveInstall

    Raises
    ------
    BraveNotFoundError
    """
    checked: list[str] = []

    # ── Executable ───────────────────────────────────────────────────────
    if exe_override:
        exe_path = Path(exe_override)
        if not exe_path.exists():
            raise BraveNotFoundError(
                [f"Configured BRAVE_EXECUTABLE_PATH={exe_override} (does not exist)"]
            )
        logger.info("Using configured Brave executable: %s", exe_path)
        found_method = "BRAVE_EXECUTABLE_PATH override"
    else:
        exe_path, found_method = _find_executable(checked)

    # ── User-data directory ───────────────────────────────────────────────
    if user_data_override:
        ud = Path(user_data_override)
        if not ud.exists():
            logger.warning(
                "BRAVE_USER_DATA_DIR=%s does not exist — "
                "it will be created by Brave on first launch.",
                user_data_override,
            )
        user_data = ud
    else:
        user_data = _detect_user_data_dir(exe_path)
        if user_data is None:
            local_app = os.environ.get("LOCALAPPDATA", str(Path.home()))
            user_data = (
                Path(local_app) / "BraveSoftware" / "Brave-Browser" / "User Data"
            )
            logger.warning(
                "Could not locate existing Brave user-data directory. "
                "Playwright will create a fresh profile at: %s",
                user_data,
            )

    install = BraveInstall(
        executable=exe_path,
        user_data_dir=user_data,
        profile_directory=profile_directory,
        detection_method=found_method,
    )

    logger.info(
        "Brave detected:\n  executable : %s\n  user data  : %s\n  profile    : %s",
        install.executable,
        install.user_data_dir,
        install.profile_directory,
    )
    return install


def list_detection_candidates() -> list[dict]:
    """
    Return all candidate locations (exists or not) as a list of dicts.
    Useful for diagnostics and testing without raising.
    """
    all_candidates = _registry_candidates() + _filesystem_candidates()

    seen: set[str] = set()
    result = []
    for raw_path, method in all_candidates:
        norm = raw_path.strip().strip('"')
        if norm.lower() in seen:
            continue
        seen.add(norm.lower())
        p = Path(norm)
        result.append({"path": str(p), "method": method, "exists": p.exists()})
    return result
