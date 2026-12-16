"""Batch import and authorized browser-search entry point.

Use ``--import`` to process a local CSV or JSON file. Otherwise, the legacy
browser-search path starts only when both Indeed browser collection and the
written-authorization confirmation are enabled in configuration. A manual
Indeed login is not authorization. When the gate is off, enabled local import
providers can still run.

This command does not bypass verification or access controls, rotate proxies,
use stealth plugins, or store browser credentials and cookies.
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


_APP_DATA_DIR = Path(__file__).resolve().parent / "data"


def _close_browser_session(playwright_instance, context, *, attached: bool = False) -> None:
    if attached:
        if playwright_instance is not None:
            try:
                playwright_instance.stop()
            except Exception as exc:
                logger.warning("Could not disconnect from Brave cleanly: %s", exc)
        return

    browser = None
    if context is not None:
        try:
            browser = context.browser
        except Exception as exc:
            logger.warning("Could not inspect browser context during shutdown: %s", exc)
        try:
            context.close()
        except Exception as exc:
            logger.warning("Could not close browser context cleanly: %s", exc)
    if browser is not None:
        try:
            browser.close()
        except Exception as exc:
            logger.warning("Could not close browser process cleanly: %s", exc)
    if playwright_instance is not None:
        try:
            playwright_instance.stop()
        except Exception as exc:
            logger.warning("Could not stop Playwright cleanly: %s", exc)


def _launch_browser_session(config: AppConfig):
    """Attach to Brave or launch another selected browser with an app profile."""
    from playwright.sync_api import sync_playwright
    from services.browser_detector import (
        detect_browsers,
        get_browser_by_id,
    )

    if config.browser_engine == "brave":
        from services.brave_cdp import connect_to_running_brave

        try:
            attached = connect_to_running_brave(config.brave_cdp_endpoint)
        except (RuntimeError, ValueError) as exc:
            raise RuntimeError(str(exc)) from exc
        logger.info(
            "Attached to the existing Brave Indeed tab at %s",
            attached.page.url,
        )
        return (
            attached.playwright,
            attached.context,
            attached.page,
            True,
        )

    if config.browser_engine in {"chromium", "default", "system"}:
        browser = next((item for item in detect_browsers() if item.is_default), None)
        if browser is None:
            raise RuntimeError(
                "The Windows default browser could not be detected. Select an "
                "installed browser in the dashboard."
            )
    else:
        browser = get_browser_by_id(config.browser_engine)

    if browser is None:
        raise RuntimeError(
            f"Selected browser '{config.browser_engine}' is not installed or supported."
        )
    if not browser.executable.is_file():
        raise RuntimeError(
            f"Selected browser executable is missing: {browser.executable}"
        )
    if browser.playwright_engine not in {"chromium", "firefox"}:
        raise RuntimeError(
            f"Playwright engine '{browser.playwright_engine}' is not supported."
        )

    logger.info("Launching selected browser %s: %s", browser.name, browser.executable)
    playwright_instance = sync_playwright().start()
    context = None
    try:
        engine = getattr(playwright_instance, browser.playwright_engine)
        launch_args = {
            "executable_path": str(browser.executable.resolve()),
            "headless": config.browser_headless,
        }

        if browser.supports_persistent_context:
            profile_path = _APP_DATA_DIR / "browser_profiles" / browser.browser_id
            profile_path.mkdir(parents=True, exist_ok=True)
            context = engine.launch_persistent_context(
                user_data_dir=str(profile_path),
                viewport={"width": 1280, "height": 800},
                **launch_args,
            )
        else:
            browser_process = engine.launch(**launch_args)
            context = browser_process.new_context(viewport={"width": 1280, "height": 800})

        pages = context.pages
        page = pages[0] if pages else context.new_page()
        return playwright_instance, context, page, False
    except Exception as exc:
        _close_browser_session(playwright_instance, context)
        raise RuntimeError(
            f"Unable to launch {browser.name} with Playwright. The selected browser "
            f"may be incompatible or its application profile may be in use: {exc}"
        ) from exc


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
        and config.indeed_playwright_authorized
    )

    # ── Variables for collecting records across all providers ──────────
    all_records: list = []
    provider_summaries: list[ProviderSummary] = []
    playwright_instance = None
    context = None
    attached_browser = False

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
        print(f"  Connecting to {config.browser_engine} browser…")

        try:
            playwright_instance, context, page, attached_browser = _launch_browser_session(config)
        except RuntimeError as exc:
            logger.critical("%s", exc)
            print(f"\n  ✗  {exc}\n")
            return 2

        if attached_browser:
            print("  ✓  Connected to your existing Brave Indeed tab.")
        else:
            print("  ✓  Browser launched. Navigating to Indeed India…")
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
                if pw_provider.blocked_detail:
                    summary.titles_blocked += 1
                # Provider stopped (blocked) — log and break
                logger.warning("Provider stopped at title '%s'. Continuing with collected data.", title)
                summary.errors.append(f"Stopped at '{title}'")
                break
            elif result.status == ProviderStatus.FAILED:
                summary.titles_failed += 1
                summary.errors.append(f"'{title}': {result.error_detail}")

            if not pw_provider.is_available:
                summary.titles_unavailable += 1
                if pw_provider.blocked_detail:
                    summary.titles_blocked += 1
                detail = pw_provider.blocked_detail or "Provider stopped."
                summary.errors.append(detail)
                logger.warning("%s", detail)
                break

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
        _close_browser_session(
            playwright_instance,
            context,
            attached=attached_browser,
        )
        logger.info("Browser session released.")

    # ── Import-only fallback when browser disabled ─────────────────────
    if config.manual_import_enabled and config.manual_import_path:
        import_records, import_summary = _run_manual_import(config, titles)
        all_records.extend(import_records)
        provider_summaries.append(import_summary)

    if not all_records:
        print("\n  No records collected.")
        if not use_browser:
            print(
                "  Automated Indeed search requires written authorization and "
                "both provider confirmation settings."
            )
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
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    _parser = _build_parser()
    _args = _parser.parse_args()
    sys.exit(run(_args))
