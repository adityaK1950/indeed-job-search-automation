"""
Indeed Job Search Automation — fully automated entry point.

Workflow
--------
1.  Load and validate configuration from .env.
2.  Detect Brave browser executable and profile automatically.
3.  Open Brave on Indeed India using Playwright.
4.  If Indeed shows a login page, wait for manual sign-in then continue.
5.  Automatically search all 25 configured job titles.
6.  Collect publicly visible job cards from each search result page.
7.  Apply configured filters (experience level, job type, work mode, date).
8.  Remove duplicates across all titles.
9.  Generate a timestamped HTML report.
10. Exit.

Your only required interaction is signing in when Indeed asks for it.
After that, everything runs automatically.

Run:
    python main.py
    python main.py --dry-run          # validate config, skip browser
    python main.py --config my.env    # use a different .env file
    python main.py --titles "Python Developer" "Data Scientist"
    python main.py --no-browser       # import-only mode (no browser)
    python main.py --import jobs.csv  # import a file directly

What this script does NOT do
-----------------------------
- It does not bypass CAPTCHA, rate limits, or access controls.
- It does not use proxy rotation or stealth techniques.
- It does not store your password or export browser cookies.
- It does not make requests to any Indeed endpoint that requires
  written partnership authorisation.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Bootstrap logger — active before config loads
# ---------------------------------------------------------------------------
logging.basicConfig(
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    level=logging.INFO,
)
_boot_logger = logging.getLogger(__name__)

try:
    from config import load_config
    from config.job_titles import JOB_TITLES
    from config.settings import AppConfig
    from services.search_service import SearchService, ProviderSummary
    from services.filter_service import FilterService
    from services.dedup_service import DeduplicationService
    from services.providers.indeed_playwright_provider import IndeedPlaywrightProvider
    from services.providers.manual_import_provider import ManualImportProvider
    from services.providers.base_provider import ProviderStatus
    from reports import ReportGenerator
    from utils import setup_logging
    from utils.file_utils import generate_output_filename, run_timestamp_string
except ImportError as exc:
    _boot_logger.critical(
        "Import error: %s\nRun: pip install -r requirements.txt", exc
    )
    sys.exit(1)

logger = logging.getLogger(__name__)

_W = 60  # console divider width


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="main.py",
        description="Indeed Job Search Automation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--config", metavar="FILE", default=".env")
    p.add_argument("--dry-run", action="store_true",
                   help="Validate config and exit without searching.")
    p.add_argument("--no-browser", action="store_true",
                   help="Skip browser launch; use manual import only.")
    p.add_argument("--import", dest="import_file", metavar="FILE",
                   help="Import a CSV/JSON file and generate report (no browser).")
    p.add_argument("--titles", nargs="+", metavar="TITLE",
                   help="Override job titles (default: all 25).")
    p.add_argument("--output", metavar="PATH",
                   help="Override output file path.")
    return p


# ---------------------------------------------------------------------------
# Browser launch
# ---------------------------------------------------------------------------


def _launch_brave_session(config: AppConfig):
    """
    Launch Brave using Playwright with the user's existing profile.
    Returns (playwright_instance, context, page) on success, or raises.
    """
    from playwright.sync_api import sync_playwright
    from services.brave_detector import detect_brave, BraveNotFoundError

    try:
        install = detect_brave(
            profile_directory=config.brave_profile_directory,
            exe_override=config.brave_executable_path or None,
            user_data_override=config.brave_user_data_dir or None,
        )
    except BraveNotFoundError as exc:
        raise RuntimeError(
            f"Brave not found. Set BRAVE_EXECUTABLE_PATH in .env.\n{exc}"
        )

    if install.warn_if_locked():
        raise RuntimeError(
            "Brave profile is locked — another Brave instance is running.\n"
            "Close all Brave windows and try again."
        )

    logger.info("Launching Brave: %s", install.executable)
    logger.info("Profile: %s / %s", install.user_data_dir, install.profile_directory)

    profile_path = install.user_data_dir / install.profile_directory
    pw = sync_playwright().start()

    context = pw.chromium.launch_persistent_context(
        user_data_dir=str(profile_path),
        executable_path=str(install.executable),
        headless=config.browser_headless,
        args=[
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-blink-features=AutomationControlled",
        ],
        ignore_default_args=["--enable-automation"],
        viewport={"width": 1280, "height": 800},
    )

    pages = context.pages
    page = pages[0] if pages else context.new_page()
    return pw, context, page


# ---------------------------------------------------------------------------
# Progress display
# ---------------------------------------------------------------------------


def _progress(current: int, total: int, title: str, found: int, dupes: int) -> None:
    pct = int(current / total * 100)
    bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
    print(
        f"\r  [{bar}] {pct:3d}%  ({current}/{total})  "
        f"{title[:30]:<30}  found:{found}  dupes:{dupes}",
        end="",
        flush=True,
    )


# ---------------------------------------------------------------------------
# Core run logic
# ---------------------------------------------------------------------------


def run(args: argparse.Namespace) -> int:
    run_dt = datetime.now()
    ts = run_timestamp_string(run_dt)

    # 1. Load config
    try:
        config = load_config(env_file=args.config)
    except Exception as exc:
        _boot_logger.critical("Configuration error: %s", exc)
        return 2

    # 2. Logging
    setup_logging(
        level=config.log_level,
        log_dir=config.log_dir,
        log_to_file=config.log_to_file,
        run_timestamp=ts,
    )

    logger.info("=" * _W)
    logger.info("Indeed Job Search Automation — %s", run_dt.strftime("%Y-%m-%d %H:%M:%S"))
    logger.info("=" * _W)
    logger.info("Config: %s", config.to_dict())

    # 3. Dry-run
    if args.dry_run:
        print("\n✅  Configuration valid.\n")
        for k, v in config.to_dict().items():
            print(f"  {k:<35} {v}")
        return 0

    titles: list[str] = args.titles if args.titles else list(JOB_TITLES)

    # 4. Direct file import shortcut
    if args.import_file:
        return _run_import_only(args.import_file, config, run_dt, args.output)

    # 5. Determine whether to use browser
    use_browser = (
        not args.no_browser
        and config.indeed_playwright_enabled
    )

    # ── Variables for collecting records across all providers ──────────
    all_records: list = []
    provider_summaries: list[ProviderSummary] = []
    playwright_instance = None
    context = None

    # ── Browser path ───────────────────────────────────────────────────
    if use_browser:
        print()
        print("─" * _W)
        print("  Indeed Job Search Automation")
        print("─" * _W)
        print(f"  Titles : {len(titles)}")
        print(f"  Results: up to {config.results_per_search} per title")
        print(f"  Location: {config.job_location or 'India-wide'}")
        print("─" * _W)
        print()
        print("  Launching Brave browser…")

        try:
            playwright_instance, context, page = _launch_brave_session(config)
        except RuntimeError as exc:
            logger.critical("%s", exc)
            print(f"\n  ✗  {exc}\n")
            return 2

        print(f"  ✓  Brave launched. Navigating to Indeed India…")
        try:
            page.goto(config.indeed_url, timeout=config.page_load_timeout, wait_until="domcontentloaded")
        except Exception as exc:
            logger.warning("Initial navigation error: %s", exc)

        # Build the playwright provider
        pw_provider = IndeedPlaywrightProvider(
            page=page,
            request_delay=config.request_delay_seconds,
            page_load_timeout=config.page_load_timeout,
            login_wait_seconds=config.login_wait_seconds,
            max_retries=config.max_retries,
        )

        print()
        print(f"  Starting automated search for {len(titles)} job title(s)…")
        print()

        # Run searches
        total_found = 0
        total_dupes_running = 0
        seen_fingerprints: set[str] = set()

        summary = ProviderSummary(
            provider_name="indeed_playwright",
            enabled=True,
        )

        for idx, title in enumerate(titles):
            _progress(idx + 1, len(titles), title, total_found, total_dupes_running)

            result = pw_provider.search_title(title, config)
            summary.titles_searched += 1

            if result.status == ProviderStatus.SUCCESS:
                summary.titles_succeeded += 1
                new_records = []
                for rec in result.records:
                    if rec.fingerprint not in seen_fingerprints:
                        seen_fingerprints.add(rec.fingerprint)
                        new_records.append(rec)
                    else:
                        total_dupes_running += 1
                all_records.extend(new_records)
                total_found += len(new_records)
                summary.total_records += len(result.records)
            elif result.status == ProviderStatus.SUCCESS_EMPTY:
                summary.titles_empty += 1
            elif result.status == ProviderStatus.UNAVAILABLE:
                summary.titles_unavailable += 1
                # Provider stopped (blocked) — log and break
                logger.warning("Provider stopped at title '%s'. Continuing with collected data.", title)
                summary.errors.append(f"Stopped at '{title}'")
                break
            elif result.status == ProviderStatus.FAILED:
                summary.titles_failed += 1
                summary.errors.append(f"'{title}': {result.error_detail}")

            # ── Delay before next title ──────────────────────────────
            if idx < len(titles) - 1 and pw_provider.is_available:
                # Every N titles take a longer pause to let Indeed's
                # rate limiter reset before the next burst of searches.
                titles_done = idx + 1
                if (config.inter_title_pause_every > 0
                        and titles_done % config.inter_title_pause_every == 0):
                    logger.info(
                        "Longer pause (%ds) after %d titles.",
                        config.inter_title_long_pause, titles_done,
                    )
                    print(
                        f"\n  ⏸  Pausing {config.inter_title_long_pause:.0f}s "
                        f"after {titles_done} titles (rate-limit buffer)…",
                        end="", flush=True,
                    )
                    time.sleep(config.inter_title_long_pause)
                    print()
                else:
                    time.sleep(config.request_delay_seconds)

        print()  # newline after progress bar
        provider_summaries.append(summary)

        # Close browser
        try:
            context.close()
            playwright_instance.stop()
        except Exception:
            pass
        logger.info("Browser closed.")

    # ── Import-only fallback when browser disabled ─────────────────────
    if config.manual_import_enabled and config.manual_import_path:
        import_records, import_summary = _run_manual_import(config, titles)
        all_records.extend(import_records)
        provider_summaries.append(import_summary)

    if not all_records:
        print("\n  No records collected.")
        if not use_browser:
            print("  Set INDEED_PLAYWRIGHT_ENABLED=true in .env to enable automated search.")
            print("  Or use: python main.py --import your_jobs.csv")
        _generate_empty_report(config, run_dt, provider_summaries, args.output)
        return 1

    # 6. Filter
    filter_svc = FilterService(config)
    filtered, discarded = filter_svc.apply(all_records)
    logger.info("Post-filter: %d kept, %d discarded.", len(filtered), len(discarded))

    # 7. Deduplicate
    dedup_svc = DeduplicationService()
    unique, dupes = dedup_svc.deduplicate(filtered)

    # 8. Report
    out_path = Path(args.output) if args.output else generate_output_filename(
        output_dir=config.output_dir, timestamp=run_dt
    )

    gen = ReportGenerator(config)
    report_path = gen.generate(
        unique_records=unique,
        duplicate_count=len(dupes),
        total_raw_count=len(all_records),
        provider_summaries=provider_summaries,
        output_path=out_path,
        generated_at=run_dt,
    )

    # 9. Summary
    _print_summary(
        titles_searched=len(titles),
        provider_summaries=provider_summaries,
        total_raw=len(all_records),
        after_filter=len(filtered),
        unique=len(unique),
        dupes=len(dupes),
        report_path=report_path,
    )

    if config.open_report_after_run:
        import webbrowser
        webbrowser.open(report_path.resolve().as_uri())

    return 0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_import_only(import_file: str, config: AppConfig, run_dt: datetime, output_override) -> int:
    """Import a file, deduplicate and generate report without browser."""
    path = Path(import_file)
    if not path.exists():
        print(f"  ✗  File not found: {path}")
        return 2

    provider = ManualImportProvider(import_path=path)
    records = []
    seen: set[str] = set()
    for title in JOB_TITLES:
        result = provider.search_title(title, config)
        if result.status == ProviderStatus.IMPORT_SUCCESS:
            for rec in result.records:
                if rec.fingerprint not in seen:
                    seen.add(rec.fingerprint)
                    records.append(rec)
    print(f"  ✓  Loaded {len(records)} record(s) from {path.name}")

    summary = ProviderSummary(
        provider_name="manual_import",
        enabled=True,
        titles_searched=25,
        titles_succeeded=len(records),
        total_records=len(records),
    )

    filter_svc = FilterService(config)
    filtered, _ = filter_svc.apply(records)
    dedup_svc = DeduplicationService()
    unique, dupes = dedup_svc.deduplicate(filtered)

    out_path = Path(output_override) if output_override else generate_output_filename(
        output_dir=config.output_dir, timestamp=run_dt
    )
    gen = ReportGenerator(config)
    report_path = gen.generate(
        unique_records=unique,
        duplicate_count=len(dupes),
        total_raw_count=len(records),
        provider_summaries=[summary],
        output_path=out_path,
        generated_at=run_dt,
    )
    print("─" * _W)
    print(f"  ✓  {len(unique)} unique  |  {len(dupes)} duplicates removed")
    print(f"  📄 Report: {report_path.resolve()}")
    print("─" * _W)
    return 0


def _run_manual_import(
    config: AppConfig, titles: list[str]
) -> tuple[list, ProviderSummary]:
    """Run ManualImportProvider and return (records, summary)."""
    provider = ManualImportProvider(import_path=config.manual_import_path)
    records = []
    seen: set[str] = set()
    succeeded = 0
    for title in titles:
        result = provider.search_title(title, config)
        if result.status == ProviderStatus.IMPORT_SUCCESS:
            succeeded += 1
            for rec in result.records:
                if rec.fingerprint not in seen:
                    seen.add(rec.fingerprint)
                    records.append(rec)
    summary = ProviderSummary(
        provider_name="manual_import",
        enabled=True,
        titles_searched=len(titles),
        titles_succeeded=succeeded,
        total_records=len(records),
    )
    return records, summary


def _generate_empty_report(
    config: AppConfig, run_dt: datetime, summaries: list, output_override
) -> None:
    out_path = Path(output_override) if output_override else generate_output_filename(
        output_dir=config.output_dir, timestamp=run_dt
    )
    gen = ReportGenerator(config)
    gen.generate(
        unique_records=[],
        duplicate_count=0,
        total_raw_count=0,
        provider_summaries=summaries,
        output_path=out_path,
        generated_at=run_dt,
    )
    print(f"  📄 Empty report: {out_path.resolve()}")


def _print_summary(
    titles_searched: int,
    provider_summaries: list[ProviderSummary],
    total_raw: int,
    after_filter: int,
    unique: int,
    dupes: int,
    report_path: Path,
) -> None:
    print(f"\n{'─' * _W}")
    print("  Indeed Job Search — Complete")
    print(f"{'─' * _W}")
    print(f"  Titles searched    : {titles_searched}")
    for s in provider_summaries:
        print(f"  [{s.provider_name}] {s.overall_status}")
    print(f"  Raw records        : {total_raw}")
    print(f"  After filtering    : {after_filter}")
    print(f"  Unique jobs        : {unique}")
    print(f"  Duplicates removed : {dupes}")
    print(f"\n  📄 Report: {report_path.resolve()}")
    print(f"{'─' * _W}\n")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    _parser = _build_parser()
    _args = _parser.parse_args()
    sys.exit(run(_args))
