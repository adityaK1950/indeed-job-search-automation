"""Technical and legacy CLI configuration loaded from environment / .env.

Dashboard preferences are stored separately in SQLite. This configuration
supports local imports and the legacy CLI, including its gated Playwright
provider; it does not authorize access to any third-party service.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valid option sets — extend these to unlock new filter values
# ---------------------------------------------------------------------------

VALID_EXPERIENCE_LEVELS: frozenset[str] = frozenset(
    {"entry_level", "mid_level", "senior_level"}
)
VALID_JOB_TYPES: frozenset[str] = frozenset(
    {"fulltime", "parttime", "contract", "temporary", "internship"}
)
VALID_WORK_MODES: frozenset[str] = frozenset({"remote", "hybrid", "onsite"})
VALID_DATE_POSTED: frozenset[str] = frozenset({"today", "3days", "week", "month"})
VALID_LOG_LEVELS: frozenset[str] = frozenset(
    {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
)


@dataclass
class AppConfig:
    """Strongly-typed, validated application configuration."""

    # --- Provider toggles ---
    indeed_enabled: bool = False          # Requires written authorisation + API key
    indeed_playwright_enabled: bool = False  # Requires written authorization
    manual_import_enabled: bool = True    # Always available; uses local files
    email_alerts_enabled: bool = False    # Requires email integration setup

    # --- Manual import ---
    manual_import_path: Optional[Path] = None   # CSV or JSON file to import

    # --- Browser assistant ---
    browser_engine: str = "chromium"      # chromium | firefox | webkit | brave
    browser_headless: bool = False        # false = visible window (recommended)
    indeed_url: str = "https://in.indeed.com/"

    # --- Legacy Brave detection settings (kept for compatibility) ---
    brave_executable_path: str = ""
    brave_user_data_dir: str = ""
    brave_profile_directory: str = "Default"
    # --- Brave remote-debugging endpoint ---
    brave_cdp_endpoint: str = "http://127.0.0.1:9222"

    # --- Geography / search ---
    job_location: str = ""

    # --- Filters ---
    experience_levels: list[str] = field(default_factory=list)
    job_types: list[str] = field(default_factory=list)
    work_modes: list[str] = field(default_factory=list)
    date_posted: Optional[str] = None  # None means no filter

    # --- Pagination ---
    results_per_search: int = 30

    # --- Rate limiting / reliability ---
    request_delay_seconds: float = 4.0     # seconds between page requests
    page_load_timeout: int = 25_000        # ms to wait for a page to load
    login_wait_seconds: int = 120          # seconds to wait for manual login
    max_retries: int = 2                   # retries per failed page
    inter_title_pause_every: int = 5       # take a long pause every N titles
    inter_title_long_pause: float = 20.0   # seconds for the longer pause

    # --- Output ---
    output_dir: Path = field(default_factory=lambda: Path("output"))
    report_title: str = "Job Search Results"
    open_report_after_run: bool = False

    # --- Logging ---
    log_level: str = "INFO"
    log_dir: Path = field(default_factory=lambda: Path("logs"))
    log_to_file: bool = True

    # Explicit compliance attestation; a browser login alone is not authorization.
    indeed_written_authorization: bool = False

    # -----------------------------------------------------------------------
    # Derived helpers
    # -----------------------------------------------------------------------

    @property
    def indeed_playwright_authorized(self) -> bool:
        return (
            self.indeed_playwright_enabled
            and self.indeed_written_authorization
        )

    @property
    def hours_old(self) -> Optional[int]:
        """Convert DATE_POSTED to hours for time-based filtering."""
        mapping = {"today": 24, "3days": 72, "week": 168, "month": 720}
        return mapping.get(self.date_posted) if self.date_posted else None

    @property
    def enabled_providers(self) -> list[str]:
        """Return names of all enabled providers."""
        providers = []
        if self.indeed_playwright_authorized:
            providers.append("indeed_playwright")
        if self.indeed_enabled:
            providers.append("indeed")
        if self.manual_import_enabled:
            providers.append("manual_import")
        if self.email_alerts_enabled:
            providers.append("email_alerts")
        return providers

    def to_dict(self) -> dict:
        """Return a loggable, non-sensitive summary of the config."""
        return {
            "providers_enabled": self.enabled_providers or "(none)",
            "manual_import_path": str(self.manual_import_path) if self.manual_import_path else "(not set)",
            "browser_engine": self.browser_engine,
            "browser_headless": self.browser_headless,
            "indeed_url": self.indeed_url,
            "brave_executable_path": self.brave_executable_path or "(auto-detect)",
            "brave_user_data_dir": self.brave_user_data_dir or "(auto-detect)",
            "brave_profile_directory": self.brave_profile_directory,
            "brave_cdp_endpoint": self.brave_cdp_endpoint,
            "job_location": self.job_location or "(India-wide)",
            "experience_levels": self.experience_levels or "(all)",
            "job_types": self.job_types or "(all)",
            "work_modes": self.work_modes or "(all)",
            "date_posted": self.date_posted or "(no filter)",
            "results_per_search": self.results_per_search,
            "request_delay_seconds": self.request_delay_seconds,
            "login_wait_seconds": self.login_wait_seconds,
            "inter_title_pause_every": self.inter_title_pause_every,
            "inter_title_long_pause": self.inter_title_long_pause,
            "output_dir": str(self.output_dir),
            "report_title": self.report_title,
            "log_level": self.log_level,
            "open_report_after_run": self.open_report_after_run,
        }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _parse_csv(raw: str, valid: frozenset[str], name: str) -> list[str]:
    """
    Split a comma-separated env var into a validated list.

    Unknown values are logged as warnings and dropped rather than crashing,
    so a minor typo in .env does not abort the entire run.
    """
    if not raw.strip():
        return []
    parsed: list[str] = []
    for item in raw.split(","):
        normalised = item.strip().lower()
        if not normalised:
            continue
        if normalised in valid:
            parsed.append(normalised)
        else:
            logger.warning(
                "Unknown value '%s' for %s — ignoring. Valid options: %s",
                normalised,
                name,
                ", ".join(sorted(valid)),
            )
    return parsed


def _positive_int(raw: str, default: int, name: str) -> int:
    try:
        value = int(raw)
        if value < 1:
            raise ValueError
        return value
    except (ValueError, TypeError):
        logger.warning(
            "Invalid value '%s' for %s — using default %d.", raw, name, default
        )
        return default


def _positive_float(raw: str, default: float, name: str) -> float:
    try:
        value = float(raw)
        if value < 0:
            raise ValueError
        return value
    except (ValueError, TypeError):
        logger.warning(
            "Invalid value '%s' for %s — using default %.1f.", raw, name, default
        )
        return default


def _bool_env(raw: str, default: bool) -> bool:
    return raw.strip().lower() in {"true", "1", "yes"} if raw.strip() else default


# ---------------------------------------------------------------------------
# Public loader
# ---------------------------------------------------------------------------


def load_config(env_file: Optional[str | Path] = None) -> AppConfig:
    """
    Load, validate and return an AppConfig.

    Parameters
    ----------
    env_file:
        Path to a .env file.  Defaults to ``.env`` in the current working
        directory.  Pass a falsy value to skip file loading entirely
        (useful in tests that set env vars directly).
    """
    if env_file is None:
        env_file = Path(".env")

    if env_file and Path(env_file).exists():
        load_dotenv(dotenv_path=env_file, override=False)
        logger.debug("Loaded environment from %s", env_file)
    else:
        logger.debug("No .env file found — relying on existing environment variables.")

    g = os.environ.get  # shorthand

    # --- Provider toggles ---
    indeed_enabled = _bool_env(g("INDEED_ENABLED", "false"), default=False)
    indeed_playwright_enabled = _bool_env(
        g("INDEED_PLAYWRIGHT_ENABLED", "false"), default=False
    )
    indeed_written_authorization = _bool_env(
        g("INDEED_WRITTEN_AUTHORIZATION", "false"), default=False
    )
    manual_import_enabled = _bool_env(g("MANUAL_IMPORT_ENABLED", "true"), default=True)
    email_alerts_enabled = _bool_env(g("EMAIL_ALERTS_ENABLED", "false"), default=False)

    # --- Manual import path ---
    raw_import_path = g("MANUAL_IMPORT_PATH", "").strip()
    manual_import_path: Optional[Path] = Path(raw_import_path) if raw_import_path else None

    # --- Browser assistant ---
    browser_engine = g("BROWSER_ENGINE", "chromium").strip().lower() or "chromium"
    browser_headless = _bool_env(g("BROWSER_HEADLESS", "false"), default=False)
    indeed_url = g("INDEED_URL", "https://in.indeed.com/").strip() or "https://in.indeed.com/"

    brave_executable_path = g("BRAVE_EXECUTABLE_PATH", "").strip()
    brave_user_data_dir = g("BRAVE_USER_DATA_DIR", "").strip()
    brave_profile_directory = g("BRAVE_PROFILE_DIRECTORY", "Default").strip() or "Default"

    # --- Brave-specific ---
    brave_cdp_endpoint = (
        g("BRAVE_CDP_ENDPOINT", "http://127.0.0.1:9222").strip()
        or "http://127.0.0.1:9222"
    )

    # --- Geography ---
    job_location = g("JOB_LOCATION", "").strip()

    # --- Filters ---
    experience_levels = _parse_csv(
        g("EXPERIENCE_LEVEL", ""), VALID_EXPERIENCE_LEVELS, "EXPERIENCE_LEVEL"
    )
    job_types = _parse_csv(g("JOB_TYPE", ""), VALID_JOB_TYPES, "JOB_TYPE")
    work_modes = _parse_csv(g("WORK_MODE", ""), VALID_WORK_MODES, "WORK_MODE")

    raw_date = g("DATE_POSTED", "").strip().lower()
    if raw_date and raw_date not in VALID_DATE_POSTED:
        logger.warning(
            "Unknown DATE_POSTED value '%s' — no date filter applied. "
            "Valid options: %s",
            raw_date,
            ", ".join(sorted(VALID_DATE_POSTED)),
        )
        date_posted: Optional[str] = None
    else:
        date_posted = raw_date or None

    # --- Pagination ---
    results_per_search = _positive_int(g("RESULTS_PER_SEARCH", "30"), 30, "RESULTS_PER_SEARCH")

    # --- Rate limiting / reliability ---
    request_delay_seconds = _positive_float(g("REQUEST_DELAY_SECONDS", "4.0"), 4.0, "REQUEST_DELAY_SECONDS")
    page_load_timeout = _positive_int(g("PAGE_LOAD_TIMEOUT", "25000"), 25000, "PAGE_LOAD_TIMEOUT")
    login_wait_seconds = _positive_int(g("LOGIN_WAIT_SECONDS", "120"), 120, "LOGIN_WAIT_SECONDS")
    max_retries = _positive_int(g("MAX_RETRIES", "2"), 2, "MAX_RETRIES")
    inter_title_pause_every = _positive_int(g("INTER_TITLE_PAUSE_EVERY", "5"), 5, "INTER_TITLE_PAUSE_EVERY")
    inter_title_long_pause = _positive_float(g("INTER_TITLE_LONG_PAUSE", "20"), 20.0, "INTER_TITLE_LONG_PAUSE")

    # --- Output ---
    output_dir = Path(g("OUTPUT_DIR", "output").strip() or "output")
    report_title = (
        g("REPORT_TITLE", "Job Search Results").strip() or "Job Search Results"
    )
    open_report = _bool_env(g("OPEN_REPORT_AFTER_RUN", "false"), default=False)

    # --- Logging ---
    raw_log = g("LOG_LEVEL", "INFO").strip().upper()
    if raw_log not in VALID_LOG_LEVELS:
        logger.warning("Unknown LOG_LEVEL '%s' — defaulting to INFO.", raw_log)
        raw_log = "INFO"
    log_dir = Path(g("LOG_DIR", "logs").strip() or "logs")
    log_to_file = _bool_env(g("LOG_TO_FILE", "true"), default=True)

    config = AppConfig(
        indeed_enabled=indeed_enabled,
        indeed_playwright_enabled=indeed_playwright_enabled,
        indeed_written_authorization=indeed_written_authorization,
        manual_import_enabled=manual_import_enabled,
        email_alerts_enabled=email_alerts_enabled,
        manual_import_path=manual_import_path,
        browser_engine=browser_engine,
        browser_headless=browser_headless,
        indeed_url=indeed_url,
        brave_executable_path=brave_executable_path,
        brave_user_data_dir=brave_user_data_dir,
        brave_profile_directory=brave_profile_directory,
        brave_cdp_endpoint=brave_cdp_endpoint,
        job_location=job_location,
        experience_levels=experience_levels,
        job_types=job_types,
        work_modes=work_modes,
        date_posted=date_posted,
        results_per_search=results_per_search,
        request_delay_seconds=request_delay_seconds,
        page_load_timeout=page_load_timeout,
        login_wait_seconds=login_wait_seconds,
        max_retries=max_retries,
        inter_title_pause_every=inter_title_pause_every,
        inter_title_long_pause=inter_title_long_pause,
        output_dir=output_dir,
        report_title=report_title,
        open_report_after_run=open_report,
        log_level=raw_log,
        log_dir=log_dir,
        log_to_file=log_to_file,
    )

    # Ensure required directories exist
    output_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    return config
