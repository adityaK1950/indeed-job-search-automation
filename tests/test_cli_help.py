"""CLI help must stay usable in legacy Windows console encodings."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("script", "expected_text"),
    [
        ("main.py", "written-authorization confirmation"),
        ("browser_assistant.py", "does not read content from Indeed pages"),
    ],
)
def test_cli_help_uses_accurate_description_without_encoding_failure(
    script: str,
    expected_text: str,
) -> None:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "cp1252"

    result = subprocess.run(
        [sys.executable, script, "--help"],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        timeout=15,
        check=False,
    )

    output = (result.stdout + result.stderr).decode("cp1252", errors="replace")
    assert result.returncode == 0, output
    assert expected_text in output
