"""
Indeed Job Search Browser Assistant
=====================================

This script opens Brave (or Chromium) on Indeed India and provides a
terminal-based search assistant that lets you work through all 25 job
titles without typing them manually.

What this script does
----------------------
1. Detects your installed Brave browser automatically (registry, filesystem, PATH).
2. Opens Brave using your existing profile so your Indeed login is preserved.
3. Shows a numbered menu of all 25 configured job titles.
4. Lets you copy any title to the clipboard with a single key press.
5. Keeps the browser open while you search, browse, and collect jobs manually.
6. Collects pasted job text or plain job URLs from you.
7. Processes collected jobs through the standard pipeline:
     normalise → filter → deduplicate → HTML report.

What this script does NOT do
------------------------------
- It does not search Indeed automatically.
- It does not click buttons, fill forms, or submit searches.
- It does not read content from Indeed pages.
- It does not bypass login, CAPTCHA, or any access control.
- It does not store, copy or export your passwords or browser cookies.

You remain in full control of the browser at all times.

Usage
------
    python browser_assistant.py                     (opens Brave)
    python browser_assistant.py --headless          (skip browser, import-only)
    python browser_assistant.py --import jobs.csv   (import file, generate report)
    python browser_assistant.py --config my.env

Configuration (.env)
---------------------
    BROWSER_ENGINE=brave               # or chromium / firefox / webkit
    BRAVE_EXECUTABLE_PATH=             # leave blank to auto-detect
    BRAVE_USER_DATA_DIR=               # leave blank to auto-detect
    BRAVE_PROFILE_DIRECTORY=Default    # or Profile 2, etc.

Profile locking
---------------
Playwright and Brave cannot share the same profile simultaneously.
Close all Brave windows before running this script when using
BROWSER_ENGINE=brave.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Bootstrap logger before config is loaded
# ---------------------------------------------------------------------------
logging.basicConfig(
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    level=logging.INFO,
)
_boot = logging.getLogger(__name__)

try:
    from config import load_config
    from config.job_titles import JOB_TITLES
    from config.settings import AppConfig
    from models.job import NormalisedJobRecord
    from services.filter_service import FilterService
    from services.dedup_service import DeduplicationService
    from services.providers.manual_import_provider import ManualImportProvider
    from services.providers.paste_import_provider import parse_pasted_text
    from services.providers.base_provider import ProviderStatus
    from services.search_service import ProviderSummary
    from reports import ReportGenerator
    from utils import setup_logging
    from utils.file_utils import generate_output_filename, run_timestamp_string
except ImportError as exc:
    _boot.critical("Import error: %s\nRun: pip install -r requirements.txt", exc)
    # Only exit when running as a script, not when imported by pytest
    if __name__ == "__main__":
        sys.exit(1)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional clipboard support (pyperclip) — gracefully absent if not installed
# ---------------------------------------------------------------------------
try:
    import pyperclip as _pyperclip
    _CLIPBOARD_OK = True
except ImportError:
    _CLIPBOARD_OK = False

# ─────────────────────────────────────────────────────────────────────────────
# Grouped job titles for the menu display
# ─────────────────────────────────────────────────────────────────────────────

_TITLE_GROUPS = {
    "🐍  Python & Backend": [
        "Python Developer",
        "Junior Python Developer",
        "Python Backend Developer",
        "Backend Software Engineer",
        "Software Developer",
    ],
    "🤖  AI & Machine Learning": [
        "Junior AI Engineer",
        "AI/ML Engineer",
        "Junior Machine Learning Engineer",
        "Generative AI Engineer",
        "LLM Engineer",
        "Applied AI Engineer",
        "AI Application Developer",
        "NLP Engineer",
        "Junior Data Scientist",
        "Machine Learning Developer",
        "RAG Developer",
        "LLM Application Developer",
        "AI Automation Engineer",
        "AI Agent Developer",
        "GenAI Application Engineer",
    ],
    "📊  Data & Engineering": [
        "Data Scientist",
        "Python Data Engineer",
        "Junior Data Engineer",
        "Data Analyst",
        "ETL Developer",
    ],
}


# ─────────────────────────────────────────────────────────────────────────────
# BrowserSession — thin Playwright wrapper (Chromium or Brave)
# ─────────────────────────────────────────────────────────────────────────────

class BrowserSession:
    """
    Opens a browser window (Brave or Chromium) on Indeed India and keeps it alive.

    When ``engine == "brave"``, Playwright connects to the installed Brave binary
    using a persistent browser context so the existing Indeed login session is
    preserved.  No automated interaction with Indeed's pages is performed.

    Profile locking
    ---------------
    Brave locks its profile directory while it is running.  Playwright cannot
    share a profile with an already-running Brave instance.  If a lock is
    detected, the session is not launched and a clear message is shown.
    """

    def __init__(
        self,
        indeed_url: str,
        headless: bool,
        engine: str = "chromium",
        executable_path: str = "",
        user_data_dir: str = "",
        profile_directory: str = "Default",
    ):
        self._indeed_url = indeed_url
        self._headless = headless
        self._engine = engine.lower().strip()
        self._executable_path = executable_path.strip()
        self._user_data_dir = user_data_dir.strip()
        self._profile_directory = profile_directory.strip() or "Default"
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def launch(self) -> bool:
        """
        Launch the browser and open Indeed India.
        Returns True on success, False on any failure.
        """
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.warning(
                "Playwright is not installed.  "
                "Run: pip install playwright && python -m playwright install chromium"
            )
            return False

        if self._engine == "brave":
            return self._launch_brave(sync_playwright)
        else:
            return self._launch_chromium(sync_playwright)

    def bring_to_front(self) -> None:
        try:
            if self._page:
                self._page.bring_to_front()
        except Exception:
            pass

    def navigate(self, url: str) -> None:
        try:
            if self._page:
                self._page.goto(url, timeout=15_000)
        except Exception as exc:
            logger.debug("Navigation error (non-fatal): %s", exc)

    def is_alive(self) -> bool:
        try:
            if self._browser:
                return self._browser.is_connected()
            if self._context:
                # persistent context — check via page list
                return len(self._context.pages) > 0
        except Exception:
            pass
        return False

    def close(self) -> None:
        self._cleanup()

    # ------------------------------------------------------------------
    # Brave launch
    # ------------------------------------------------------------------

    def _launch_brave(self, sync_playwright_fn) -> bool:
        from services.brave_detector import detect_brave, BraveNotFoundError

        # Detect Brave
        try:
            install = detect_brave(
                profile_directory=self._profile_directory,
                exe_override=self._executable_path or None,
                user_data_override=self._user_data_dir or None,
            )
        except BraveNotFoundError as exc:
            logger.error("Brave not found.\n%s", exc)
            print()
            print("  ✗  Brave browser could not be found automatically.")
            print("     Set BRAVE_EXECUTABLE_PATH in .env to the full path of brave.exe.")
            print()
            print(exc.detection_report())
            return False

        # Check for profile lock — cannot share with a running Brave instance
        if install.warn_if_locked():
            print()
            print("  ✗  Brave is already running with this profile.")
            print("     Close all Brave windows, then run this script again.")
            print(f"     Profile: {install.user_data_dir / install.profile_directory}")
            print()
            print("  ℹ  If Brave is not visibly open, check Task Manager for")
            print("     background Brave processes and end them.")
            return False

        # Build user-data path for Playwright (profile is a sub-dir of user_data_dir)
        # Playwright's launch_persistent_context takes the profile dir directly
        profile_path = install.user_data_dir / install.profile_directory
        logger.info(
            "Launching Brave:\n  exe     : %s\n  profile : %s",
            install.executable,
            profile_path,
        )

        try:
            self._playwright = sync_playwright_fn().start()
            # Use chromium launcher (Brave is Chromium-based) with the Brave binary
            self._context = self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_path),
                executable_path=str(install.executable),
                headless=self._headless,
                args=[
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-blink-features=AutomationControlled",
                ],
                viewport={"width": 1280, "height": 800},
                ignore_default_args=["--enable-automation"],
            )
            # Reuse existing page or open a new one
            pages = self._context.pages
            self._page = pages[0] if pages else self._context.new_page()
            self._page.goto(self._indeed_url, timeout=30_000)
            logger.info("Brave opened at %s (profile: %s)", self._indeed_url, install.profile_directory)
            return True
        except Exception as exc:
            logger.error("Failed to launch Brave: %s", exc)
            self._cleanup()
            return False

    # ------------------------------------------------------------------
    # Chromium launch (original behaviour, unchanged)
    # ------------------------------------------------------------------

    def _launch_chromium(self, sync_playwright_fn) -> bool:
        try:
            self._playwright = sync_playwright_fn().start()
            launcher = getattr(self._playwright, self._engine)
            self._browser = launcher.launch(headless=self._headless)
            context = self._browser.new_context(viewport={"width": 1280, "height": 800})
            self._page = context.new_page()
            self._page.goto(self._indeed_url, timeout=30_000)
            logger.info("Browser opened: %s", self._indeed_url)
            return True
        except Exception as exc:
            logger.error("Failed to launch browser: %s", exc)
            self._cleanup()
            return False

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def _cleanup(self) -> None:
        for attr in ("_context", "_browser"):
            obj = getattr(self, attr, None)
            if obj:
                try:
                    obj.close()
                except Exception:
                    pass
                setattr(self, attr, None)
        if self._playwright:
            try:
                self._playwright.stop()
            except Exception:
                pass
            self._playwright = None
        self._page = None


# ─────────────────────────────────────────────────────────────────────────────
# Terminal UI helpers
# ─────────────────────────────────────────────────────────────────────────────

_W = 60  # column width for dividers

def _divider(char: str = "─") -> None:
    print(char * _W)

def _header(text: str) -> None:
    _divider()
    print(f"  {text}")
    _divider()

def _copy_to_clipboard(text: str) -> bool:
    if _CLIPBOARD_OK:
        try:
            _pyperclip.copy(text)
            return True
        except Exception:
            pass
    return False

def _print_title_menu() -> None:
    """Print the numbered title menu."""
    print()
    _header("Job Title Search Assistant")
    n = 1
    for group, titles in _TITLE_GROUPS.items():
        print(f"\n  {group}")
        for title in titles:
            print(f"    [{n:>2}]  {title}")
            n += 1
    print()

def _print_main_menu() -> None:
    _divider()
    print("  MENU")
    _divider()
    print("  [T]  Show job titles / copy a title to clipboard")
    print("  [P]  Paste job details (text or URL)")
    print("  [F]  Import from file (CSV or JSON)")
    print("  [S]  Show collected jobs so far")
    print("  [G]  Generate HTML report and exit")
    print("  [B]  Bring browser to front")
    print("  [Q]  Quit (generates report if jobs collected)")
    _divider()

def _ask(prompt: str, default: str = "") -> str:
    try:
        val = input(prompt)
        return val.strip() if val.strip() else default
    except (KeyboardInterrupt, EOFError):
        return default


# ─────────────────────────────────────────────────────────────────────────────
# Multi-line paste reader
# ─────────────────────────────────────────────────────────────────────────────

def _read_paste() -> str:
    """
    Read multi-line pasted text from the terminal.

    The user pastes text and then presses Enter on a blank line to finish.
    A timeout message after 5 seconds of inactivity is not shown — we just
    wait until the blank line.
    """
    print()
    print("  Paste the job text below.")
    print("  You can paste:")
    print("    • Full page text copied from an Indeed job page")
    print("    • One or more Indeed job URLs (one per line)")
    print("    • Key-value text like:  Job Title: Python Developer")
    print()
    print("  Press Enter on a blank line when done.")
    print()

    lines: list[str] = []
    consecutive_blank = 0
    while True:
        try:
            line = input()
        except (KeyboardInterrupt, EOFError):
            break
        if line.strip() == "":
            consecutive_blank += 1
            if consecutive_blank >= 1 and lines:
                break
            lines.append("")
        else:
            consecutive_blank = 0
            lines.append(line)

    return "\n".join(lines).strip()


# ─────────────────────────────────────────────────────────────────────────────
# File import helper
# ─────────────────────────────────────────────────────────────────────────────

def _import_from_file(path_str: str, config: AppConfig) -> list[NormalisedJobRecord]:
    """Import records from a CSV or JSON file using ManualImportProvider."""
    path = Path(path_str.strip())
    if not path.exists():
        print(f"  ✗  File not found: {path}")
        return []

    provider = ManualImportProvider(import_path=path)
    # Search all 25 titles so every record in the file is captured
    records: list[NormalisedJobRecord] = []
    seen_fingerprints: set[str] = set()
    for title in JOB_TITLES:
        result = provider.search_title(title, config)
        if result.status == ProviderStatus.IMPORT_SUCCESS:
            for rec in result.records:
                if rec.fingerprint not in seen_fingerprints:
                    seen_fingerprints.add(rec.fingerprint)
                    records.append(rec)
    print(f"  ✓  Loaded {len(records)} record(s) from {path.name}")
    return records


# ─────────────────────────────────────────────────────────────────────────────
# Report generation helper
# ─────────────────────────────────────────────────────────────────────────────

def _generate_report(
    records: list[NormalisedJobRecord],
    config: AppConfig,
    run_dt: datetime,
) -> Optional[Path]:
    """Filter, deduplicate and generate the HTML report."""
    if not records:
        print("\n  No jobs collected — nothing to report.\n")
        return None

    # Filter
    filter_svc = FilterService(config)
    filtered, discarded = filter_svc.apply(records)

    # Deduplicate
    dedup_svc = DeduplicationService()
    unique, dupes = dedup_svc.deduplicate(filtered)

    # Build a simple provider summary for the report
    source_names = sorted({r.source for r in unique if r.source})
    summaries = [
        ProviderSummary(
            provider_name=name,
            enabled=True,
            titles_searched=len(JOB_TITLES),
            titles_succeeded=sum(1 for r in unique if r.source == name),
            total_records=sum(1 for r in unique if r.source == name),
        )
        for name in source_names
    ] or [
        ProviderSummary(
            provider_name="manual_collection",
            enabled=True,
            titles_searched=len(JOB_TITLES),
            titles_succeeded=len(unique),
            total_records=len(unique),
        )
    ]

    # Output path
    out_path = generate_output_filename(
        output_dir=config.output_dir,
        timestamp=run_dt,
    )

    gen = ReportGenerator(config)
    report_path = gen.generate(
        unique_records=unique,
        duplicate_count=len(dupes),
        total_raw_count=len(records),
        provider_summaries=summaries,
        output_path=out_path,
        generated_at=run_dt,
    )

    _divider("═")
    print(f"  ✓  {len(unique)} unique job(s)  |  {len(dupes)} duplicate(s) removed")
    print(f"  📄 Report: {report_path.resolve()}")
    _divider("═")
    return report_path


# ─────────────────────────────────────────────────────────────────────────────
# Main assistant loop
# ─────────────────────────────────────────────────────────────────────────────

def run_assistant(args: argparse.Namespace) -> int:
    run_dt = datetime.now()
    ts = run_timestamp_string(run_dt)

    # Load config
    config = load_config(env_file=args.config)
    setup_logging(
        level=config.log_level,
        log_dir=config.log_dir,
        log_to_file=config.log_to_file,
        run_timestamp=ts,
    )

    # Determine browser settings from config + env overrides
    indeed_url = os.environ.get("INDEED_URL", config.indeed_url).strip() or "https://in.indeed.com/"
    browser_engine = os.environ.get("BROWSER_ENGINE", config.browser_engine).strip().lower() or "chromium"
    headless_raw = os.environ.get("BROWSER_HEADLESS", str(config.browser_headless)).strip().lower()
    headless = headless_raw in {"true", "1", "yes"}

    # --headless flag overrides .env
    if args.headless:
        headless = True

    # Collected records accumulate here across the whole session
    collected: list[NormalisedJobRecord] = []

    # ── Handle --import shortcut ──────────────────────────────────────────
    if args.import_file:
        recs = _import_from_file(args.import_file, config)
        collected.extend(recs)
        _generate_report(collected, config, run_dt)
        return 0

    # ── Print welcome ─────────────────────────────────────────────────────
    print()
    _header("Indeed Job Search — Browser Assistant")
    print()
    print("  This tool opens Indeed India in a browser window.")
    print("  You search and browse manually — Python never touches")
    print("  Indeed's pages automatically.")
    print()
    print("  After finding a job you want to save:")
    print("    1. Copy the job page text or just the URL.")
    print("    2. Come back here and choose [P] Paste.")
    print()

    # ── Launch browser (unless headless/skip) ────────────────────────────
    browser = BrowserSession(
        indeed_url=indeed_url,
        headless=headless,
        engine=browser_engine,
        executable_path=config.brave_executable_path,
        user_data_dir=config.brave_user_data_dir,
        profile_directory=config.brave_profile_directory,
    )
    browser_available = False

    if not headless:
        engine_label = "Brave" if browser_engine == "brave" else browser_engine.title()
        print(f"  Launching {engine_label}…")
        browser_available = browser.launch()
        if browser_available:
            print(f"  ✓  {engine_label} open at {indeed_url}")
            if browser_engine == "brave":
                print("  ℹ  Using your existing Brave profile — Indeed login should be preserved.")
            else:
                print("  ℹ  Log in manually if Indeed asks you to.")
        else:
            print(f"  ✗  Could not launch {engine_label}.")
            if browser_engine == "brave":
                print("     Check the error above, then set BRAVE_EXECUTABLE_PATH in .env")
                print("     if auto-detection did not find your Brave installation.")
            else:
                print("     Install Chromium: python -m playwright install chromium")
            print("     Continuing in manual-import-only mode.\n")
    else:
        print("  Running in headless / no-browser mode.")
        print("  Use [F] to import a file or [P] to paste job details.\n")

    # ── Main interaction loop ─────────────────────────────────────────────
    _print_main_menu()
    while True:
        choice = _ask("\n  Your choice: ").upper()

        # ── [T] Show title menu ───────────────────────────────────────────
        if choice == "T":
            _print_title_menu()
            num_str = _ask(
                "  Enter title number to copy to clipboard (or Enter to skip): "
            )
            if num_str.isdigit():
                n = int(num_str)
                if 1 <= n <= len(JOB_TITLES):
                    title = JOB_TITLES[n - 1]
                    copied = _copy_to_clipboard(title)
                    if copied:
                        print(f"  ✓  Copied to clipboard: {title}")
                    else:
                        print(f'  Title: "{title}"')
                        print("  (Install pyperclip for clipboard: pip install pyperclip)")
                else:
                    print(f"  Number must be 1–{len(JOB_TITLES)}.")

        # ── [P] Paste job text ────────────────────────────────────────────
        elif choice == "P":
            # Let user optionally tag which keyword they were searching
            kw = _ask(
                "  Which job title were you searching? "
                "(Enter to skip): "
            ) or None
            text = _read_paste()
            if text:
                new_records = parse_pasted_text(
                    text,
                    search_keyword=kw,
                    source="indeed_manual",
                )
                if new_records:
                    collected.extend(new_records)
                    print(
                        f"\n  ✓  Added {len(new_records)} record(s).  "
                        f"Total collected: {len(collected)}"
                    )
                else:
                    print(
                        "  ✗  Could not extract job details from pasted text.\n"
                        "     Try pasting just the job URL or a file with [F]."
                    )
            else:
                print("  (Nothing pasted.)")

        # ── [F] Import file ───────────────────────────────────────────────
        elif choice == "F":
            path_str = _ask("  File path (CSV or JSON): ")
            if path_str:
                recs = _import_from_file(path_str, config)
                collected.extend(recs)

        # ── [S] Show collected ────────────────────────────────────────────
        elif choice == "S":
            if not collected:
                print("  No jobs collected yet.")
            else:
                print(f"\n  Collected {len(collected)} record(s):\n")
                for i, r in enumerate(collected, 1):
                    title = r.title or "(no title)"
                    company = r.company or "—"
                    url = r.job_url or ""
                    short_url = (url[:55] + "…") if len(url) > 55 else url
                    print(f"    {i:>3}.  {title[:35]:<35}  {company[:22]:<22}  {short_url}")
                print()

        # ── [G] Generate report ───────────────────────────────────────────
        elif choice == "G":
            browser.close()
            _generate_report(collected, config, run_dt)
            return 0

        # ── [B] Bring browser to front ────────────────────────────────────
        elif choice == "B":
            if browser_available and browser.is_alive():
                browser.bring_to_front()
                print("  Browser brought to front.")
            else:
                print("  Browser is not running.")

        # ── [Q] Quit ──────────────────────────────────────────────────────
        elif choice in {"Q", "EXIT", "QUIT"}:
            browser.close()
            if collected:
                confirm = _ask(
                    f"  Generate report for {len(collected)} collected job(s)? [Y/n]: ",
                    default="Y",
                ).upper()
                if confirm != "N":
                    _generate_report(collected, config, run_dt)
            else:
                print("  No jobs collected.  Exiting.")
            return 0

        else:
            _print_main_menu()

    return 0


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="browser_assistant.py",
        description="Indeed Job Search Browser Assistant",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--config", metavar="FILE", default=".env",
                   help="Path to .env file (default: .env)")
    p.add_argument("--headless", action="store_true",
                   help="Skip browser launch (import-only mode)")
    p.add_argument("--import", dest="import_file", metavar="FILE",
                   help="Import a CSV/JSON file directly and generate a report (no browser)")
    return p


if __name__ == "__main__":
    _parser = _build_parser()
    _args = _parser.parse_args()
    sys.exit(run_assistant(_args))
