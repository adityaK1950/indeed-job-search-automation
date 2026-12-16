"""Keep the committed environment template aligned with supported settings."""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

_RUNTIME_SETTINGS = {
    "BROWSER_ENGINE",
    "BROWSER_HEADLESS",
    "INDEED_URL",
    "BRAVE_CDP_ENDPOINT",
    "BRAVE_EXECUTABLE_PATH",
    "BRAVE_USER_DATA_DIR",
    "BRAVE_PROFILE_DIRECTORY",
    "INDEED_ENABLED",
    "INDEED_PLAYWRIGHT_ENABLED",
    "INDEED_WRITTEN_AUTHORIZATION",
    "MANUAL_IMPORT_ENABLED",
    "EMAIL_ALERTS_ENABLED",
    "INDEED_API_KEY",
    "MANUAL_IMPORT_PATH",
    "EMAIL_ALERTS_PATH",
    "EXPERIENCE_LEVEL",
    "JOB_TYPE",
    "WORK_MODE",
    "DATE_POSTED",
    "JOB_LOCATION",
    "RESULTS_PER_SEARCH",
    "REQUEST_DELAY_SECONDS",
    "PAGE_LOAD_TIMEOUT",
    "LOGIN_WAIT_SECONDS",
    "MAX_RETRIES",
    "INTER_TITLE_PAUSE_EVERY",
    "INTER_TITLE_LONG_PAUSE",
    "OUTPUT_DIR",
    "REPORT_TITLE",
    "OPEN_REPORT_AFTER_RUN",
    "LOG_LEVEL",
    "LOG_DIR",
    "LOG_TO_FILE",
}


def test_env_example_documents_supported_settings_and_safe_import_defaults() -> None:
    template = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    documented = set(
        re.findall(r"^\s*#?\s*([A-Z][A-Z0-9_]*)=", template, re.MULTILINE)
    )
    active_values = dict(
        re.findall(r"^([A-Z][A-Z0-9_]*)=(.*)$", template, re.MULTILINE)
    )

    assert _RUNTIME_SETTINGS <= documented
    assert active_values["MANUAL_IMPORT_PATH"] == ""
    assert active_values["INDEED_PLAYWRIGHT_ENABLED"] == "false"
    assert active_values["INDEED_WRITTEN_AUTHORIZATION"] == "false"
