"""
FastAPI application — backend for the Indeed Job Search dashboard.

Endpoints
---------
  GET  /api/health
  GET  /api/browsers           — detect installed browsers
  GET  /api/settings           — load app settings
  PUT  /api/settings           — save app settings
  GET  /api/titles             — all 25 job titles (grouped)
  GET  /api/configs            — list search configs
  POST /api/configs            — create/update search config
  GET  /api/configs/{id}
  DELETE /api/configs/{id}
  GET  /api/sessions           — list recent search sessions
  GET  /api/sessions/{id}      — session detail + errors
  POST /api/search/start       — start a new search (runs in background thread)
  POST /api/search/cancel      — cancel running search
  POST /api/search/resume      — resume after manual verification
  GET  /api/search/status      — current search status (SSE-friendly polling)
  GET  /api/jobs               — list jobs (filterable)
  GET  /api/jobs/{id}
  PATCH /api/jobs/{id}/status  — update application status
  GET  /api/reports            — list generated HTML report files
  POST /api/reports/generate   — generate HTML report from session
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from db.database import get_db, Database
from services.browser_detector import detect_browsers, get_browser_by_id
from config.job_titles import JOB_TITLES
from config import load_config
from config.settings import AppConfig

logger = logging.getLogger(__name__)

app = FastAPI(title="Indeed Job Search API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# In-memory search state (single search at a time)
# ---------------------------------------------------------------------------

_search_state: dict = {
    "running": False,
    "session_id": None,
    "current_title": "",
    "current_index": 0,
    "total_titles": 0,
    "found": 0,
    "duplicates": 0,
    "status": "idle",          # idle | running | completed | failed | cancelled
    "error": None,
    "elapsed_seconds": 0,
    "started_at": None,
    "cancel_requested": False,
    "verification_required": False,
}
_search_lock = threading.Lock()
_verification_resume_event = threading.Event()


# ---------------------------------------------------------------------------
# Pydantic request/response models
# ---------------------------------------------------------------------------

class SettingsUpdate(BaseModel):
    browser_id: Optional[str] = None
    browser_headless: Optional[bool] = None
    indeed_browser_search_enabled: Optional[bool] = None
    indeed_written_authorization_confirmed: Optional[bool] = None
    indeed_url: Optional[str] = None
    results_per_search: Optional[int] = None
    request_delay_seconds: Optional[float] = None
    login_wait_seconds: Optional[int] = None
    inter_title_pause_every: Optional[int] = None
    inter_title_long_pause: Optional[float] = None
    output_dir: Optional[str] = None
    report_title: Optional[str] = None
    open_report_after_run: Optional[bool] = None


class SearchConfigCreate(BaseModel):
    name: str
    is_default: bool = False
    selected_titles: list[str] = Field(default_factory=list)
    experience_level: str = ""
    job_type: str = ""
    work_mode: str = ""
    date_posted: str = ""
    job_location: str = ""
    results_per_search: int = 30


class SearchStartRequest(BaseModel):
    config_id: Optional[int] = None   # None → use default config
    titles: Optional[list[str]] = None  # None → use config's selected_titles


class JobStatusUpdate(BaseModel):
    status: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_JOB_TITLE_GROUPS = {
    "Python & Backend": [
        "Python Developer", "Junior Python Developer", "Python Backend Developer",
        "Backend Software Engineer", "Software Developer",
    ],
    "AI & Machine Learning": [
        "Junior AI Engineer", "AI/ML Engineer", "Junior Machine Learning Engineer",
        "Generative AI Engineer", "LLM Engineer", "Applied AI Engineer",
        "AI Application Developer", "NLP Engineer", "Junior Data Scientist",
        "Machine Learning Developer", "RAG Developer", "LLM Application Developer",
        "AI Automation Engineer", "AI Agent Developer", "GenAI Application Engineer",
    ],
    "Data & Engineering": [
        "Data Scientist", "Python Data Engineer", "Junior Data Engineer",
        "Data Analyst", "ETL Developer",
    ],
}


def _build_app_config(db: Database, overrides: dict | None = None) -> AppConfig:
    """Build an AppConfig from DB settings, optionally overriding with a search config."""
    settings = db.get_settings()
    technical_config = load_config()
    cfg = AppConfig(
        browser_engine=(
            "chromium"
            if settings.get("browser_id") in {"", "system"}
            else settings.get("browser_id", "chromium")
        ),
        browser_headless=bool(settings.get("browser_headless", False)),
        indeed_url=settings.get("indeed_url", "https://in.indeed.com/"),
        brave_cdp_endpoint=technical_config.brave_cdp_endpoint,
        results_per_search=settings.get("results_per_search", 30),
        request_delay_seconds=float(settings.get("request_delay_seconds", 4.0)),
        page_load_timeout=25000,
        login_wait_seconds=settings.get("login_wait_seconds", 120),
        max_retries=2,
        inter_title_pause_every=settings.get("inter_title_pause_every", 5),
        inter_title_long_pause=float(settings.get("inter_title_long_pause", 20.0)),
        output_dir=Path(settings.get("output_dir", "output")),
        report_title=settings.get("report_title", "Indeed India Job Search"),
        open_report_after_run=bool(settings.get("open_report_after_run", False)),
        indeed_enabled=technical_config.indeed_enabled,
        indeed_playwright_enabled=bool(
            settings.get("indeed_browser_search_enabled", False)
        ),
        indeed_written_authorization=bool(
            settings.get("indeed_written_authorization_confirmed", False)
        ),
        manual_import_enabled=technical_config.manual_import_enabled,
        manual_import_path=technical_config.manual_import_path,
        email_alerts_enabled=technical_config.email_alerts_enabled,
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
        log_dir=Path("logs"),
        log_to_file=True,
    )
    if overrides:
        for k, v in overrides.items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
    return cfg


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

def _system_default_browser_id() -> str | None:
    return next(
        (browser.browser_id for browser in detect_browsers() if browser.is_default),
        None,
    )


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "2.0.0"}


@app.get("/api/browsers")
def list_browsers():
    browsers = detect_browsers()
    return {"browsers": [b.to_dict() for b in browsers]}


@app.get("/api/settings")
def get_settings():
    db = get_db()
    settings = db.get_settings()
    if settings.get("browser_id") in {"", "system", "chromium"}:
        settings["browser_id"] = _system_default_browser_id() or ""
    settings["indeed_browser_search_enabled"] = bool(
        settings.get("indeed_browser_search_enabled", False)
    )
    settings["indeed_written_authorization_confirmed"] = bool(
        settings.get("indeed_written_authorization_confirmed", False)
    )
    return settings


@app.put("/api/settings")
def update_settings(body: SettingsUpdate):
    db = get_db()
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    for key in (
        "indeed_browser_search_enabled",
        "indeed_written_authorization_confirmed",
    ):
        if key in updates:
            updates[key] = int(updates[key])
    browser_id = updates.get("browser_id")
    if browser_id and browser_id not in {"system", "chromium"}:
        if get_browser_by_id(browser_id) is None:
            raise HTTPException(422, "Select a detected, supported browser")
    if updates:
        db.update_settings(**updates)
    return get_settings()


@app.get("/api/titles")
def get_titles():
    return {
        "groups": _JOB_TITLE_GROUPS,
        "all": JOB_TITLES,
        "total": len(JOB_TITLES),
    }


@app.get("/api/configs")
def list_configs():
    db = get_db()
    configs = db.list_search_configs()
    # Deserialise selected_titles JSON
    for c in configs:
        if isinstance(c.get("selected_titles"), str):
            try:
                c["selected_titles"] = json.loads(c["selected_titles"])
            except Exception:
                c["selected_titles"] = []
    return {"configs": configs}


@app.post("/api/configs")
def save_config(body: SearchConfigCreate):
    db = get_db()
    config_id = db.upsert_search_config(
        name=body.name,
        is_default=int(body.is_default),
        selected_titles=body.selected_titles,
        experience_level=body.experience_level,
        job_type=body.job_type,
        work_mode=body.work_mode,
        date_posted=body.date_posted,
        job_location=body.job_location,
        results_per_search=body.results_per_search,
    )
    return {"id": config_id, "name": body.name}


@app.get("/api/configs/{config_id}")
def get_config(config_id: int):
    db = get_db()
    cfg = db.get_search_config(config_id)
    if not cfg:
        raise HTTPException(404, "Config not found")
    if isinstance(cfg.get("selected_titles"), str):
        try:
            cfg["selected_titles"] = json.loads(cfg["selected_titles"])
        except Exception:
            cfg["selected_titles"] = []
    return cfg


@app.delete("/api/configs/{config_id}")
def delete_config(config_id: int):
    db = get_db()
    if not db.get_search_config(config_id):
        raise HTTPException(404, "Config not found")
    db.delete_search_config(config_id)
    return {"deleted": config_id}


@app.get("/api/sessions")
def list_sessions(limit: int = Query(20, ge=1, le=100)):
    db = get_db()
    return {"sessions": db.list_sessions(limit)}


@app.get("/api/sessions/{session_id}")
def get_session(session_id: int):
    db = get_db()
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    errors = db.get_session_errors(session_id)
    return {**session, "errors": errors}


@app.get("/api/search/status")
def search_status():
    with _search_lock:
        state = dict(_search_state)
    if state["started_at"]:
        state["elapsed_seconds"] = int(time.time() - state["started_at"])
    else:
        state["elapsed_seconds"] = 0
    return state


@app.post("/api/search/start")
def start_search(body: SearchStartRequest, background_tasks: BackgroundTasks):
    db = get_db()

    # Resolve titles
    if body.titles:
        titles = body.titles
        config_id = body.config_id
        cfg_overrides: dict = {}
    elif body.config_id:
        cfg = db.get_search_config(body.config_id)
        if not cfg:
            raise HTTPException(404, "Config not found")
        raw_titles = cfg.get("selected_titles", "[]")
        if isinstance(raw_titles, str):
            titles = json.loads(raw_titles)
        else:
            titles = raw_titles
        config_id = body.config_id
        cfg_overrides = {
            "job_location": cfg.get("job_location", ""),
            "experience_levels": [cfg["experience_level"]] if cfg.get("experience_level") else [],
            "job_types": [cfg["job_type"]] if cfg.get("job_type") else [],
            "work_modes": [cfg["work_mode"]] if cfg.get("work_mode") else [],
            "date_posted": cfg.get("date_posted") or None,
            "results_per_search": cfg.get("results_per_search", 30),
        }
    else:
        # Default: all 25 titles, no config
        titles = list(JOB_TITLES)
        config_id = None
        cfg_overrides = {}

    if not titles:
        raise HTTPException(400, "No job titles selected")

    app_config = _build_app_config(db, cfg_overrides)
    if not app_config.indeed_playwright_authorized:
        raise HTTPException(
            status_code=503,
            detail=(
                "Indeed browser search is unavailable until both the provider is "
                "enabled and written authorization is confirmed. A manual login "
                "does not grant authorization; use an approved provider or import "
                "job data."
            ),
        )

    with _search_lock:
        if _search_state["running"]:
            raise HTTPException(409, "A search is already running")
        _search_state.update({
            "running": True,
            "session_id": None,
            "current_title": "",
            "current_index": 0,
            "total_titles": len(titles),
            "found": 0,
            "duplicates": 0,
            "status": "starting",
            "error": None,
            "started_at": time.time(),
            "cancel_requested": False,
            "verification_required": False,
        })
        _verification_resume_event.clear()

    session_id = None
    try:
        session_id = db.create_session(config_id, len(titles))
        with _search_lock:
            _search_state.update({"session_id": session_id, "status": "running"})
        background_tasks.add_task(_run_search, session_id, titles, app_config)
    except Exception as exc:
        logger.exception("Could not start search session")
        if session_id is not None:
            try:
                db.finish_session(
                    session_id,
                    "failed",
                    error_message="Search could not be scheduled.",
                )
            except Exception:
                logger.exception("Could not mark failed search session")
        with _search_lock:
            _search_state.update({
                "running": False,
                "status": "failed",
                "error": "Search could not be started. Check the application log.",
                "verification_required": False,
            })
            _verification_resume_event.clear()
        raise HTTPException(
            status_code=500,
            detail="Search could not be started. Check the application log.",
        ) from exc

    return {"session_id": session_id, "titles_count": len(titles)}


@app.post("/api/search/cancel")
def cancel_search():
    with _search_lock:
        if not _search_state["running"]:
            return {"message": "No search is running"}
        _search_state["cancel_requested"] = True
        if _search_state["status"] in {
            "paused_verification",
            "checking_verification",
        }:
            _verification_resume_event.set()
    return {"message": "Cancellation requested"}


@app.post("/api/search/resume")
def resume_search():
    with _search_lock:
        if not _search_state["running"]:
            raise HTTPException(409, "No search is paused")
        if _search_state["status"] != "paused_verification":
            raise HTTPException(409, "Search is not waiting for verification")
        _search_state.update({
            "status": "checking_verification",
            "error": "Checking that the verification page has cleared…",
        })
        _verification_resume_event.set()
    return {
        "message": (
            "Resume requested. The search will continue only if the page no "
            "longer shows a verification challenge."
        )
    }


@app.get("/api/jobs")
def list_jobs(
    session_id: Optional[int] = None,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    db = get_db()
    jobs = db.list_jobs(session_id=session_id, keyword=keyword, status=status, limit=limit, offset=offset)
    total = db.count_jobs(session_id=session_id, status=status)
    return {"jobs": jobs, "total": total, "limit": limit, "offset": offset}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: int):
    db = get_db()
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@app.patch("/api/jobs/{job_id}/status")
def update_job_status(job_id: int, body: JobStatusUpdate):
    valid = {"Not Applied", "Saved", "Applied", "Interview", "Rejected", "Offer"}
    if body.status not in valid:
        raise HTTPException(400, f"Invalid status. Valid: {sorted(valid)}")
    db = get_db()
    db.update_job_status(job_id, body.status)
    return {"id": job_id, "status": body.status}


@app.get("/api/dashboard")
def dashboard():
    db = get_db()
    return db.get_dashboard_stats()


@app.get("/api/reports")
def list_reports():
    output_dir = Path(os.environ.get("OUTPUT_DIR", "output"))
    if not output_dir.exists():
        return {"reports": []}
    reports = []
    for f in sorted(output_dir.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True):
        reports.append({
            "filename": f.name,
            "path": str(f),
            "size_kb": round(f.stat().st_size / 1024, 1),
            "created_at": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
        })
    return {"reports": reports}


@app.get("/api/reports/{filename}")
def serve_report(filename: str):
    output_dir = Path(os.environ.get("OUTPUT_DIR", "output")).resolve()
    report_path = (output_dir / filename).resolve()
    try:
        report_path.relative_to(output_dir)
    except ValueError:
        raise HTTPException(404, "Report not found")
    if not report_path.is_file() or report_path.suffix.lower() != ".html":
        raise HTTPException(404, "Report not found")
    return FileResponse(str(report_path), media_type="text/html")


# ---------------------------------------------------------------------------
# Background search task
# ---------------------------------------------------------------------------

def _search_completion_status(summary) -> str:
    failures = summary.titles_failed + summary.titles_unavailable
    successes = summary.titles_succeeded + summary.titles_empty
    if failures == 0:
        return "completed"
    return "partial" if successes else "failed"


def _finish_cancelled_search_if_requested(
    session_id, summary, raw_count, records_with_flags, config
) -> bool:
    with _search_lock:
        cancel_requested = _search_state["cancel_requested"]
    if not cancel_requested:
        return False

    _finish_search(
        session_id,
        "cancelled",
        summary,
        raw_count,
        records_with_flags,
        config,
    )
    return True


def _wait_for_manual_verification_resume() -> bool:
    """Pause until the user explicitly resumes or cancels the active search."""
    with _search_lock:
        if _search_state["cancel_requested"]:
            return False
        _search_state.update({
            "status": "paused_verification",
            "verification_required": True,
            "error": (
                "Indeed requires manual verification. Complete it in Brave, "
                "then select Resume after verification. The page will be "
                "checked before searching continues."
            ),
        })
        _verification_resume_event.clear()

    logger.warning("Search paused for manual Indeed verification.")
    _verification_resume_event.wait()

    with _search_lock:
        if _search_state["cancel_requested"]:
            return False
        if _search_state["status"] != "checking_verification":
            return False
        _verification_resume_event.clear()
    return True


def _mark_manual_verification_resolved() -> None:
    with _search_lock:
        _search_state.update({
            "status": "running",
            "verification_required": False,
            "error": None,
        })


def _run_search(session_id: int, titles: list[str], config: AppConfig) -> None:
    """
    Execute the full search pipeline in a background thread.
    Updates _search_state as it progresses.
    Posts results to the database.
    """
    from services.providers.indeed_playwright_provider import IndeedPlaywrightProvider
    from services.filter_service import FilterService
    from services.dedup_service import DeduplicationService
    from services.search_service import ProviderSummary
    from reports.report_generator import ReportGenerator
    from utils.file_utils import generate_output_filename

    db = get_db()
    pw_instance = context = page = None
    attached_browser = False
    all_records = []
    seen_fingerprints = db.get_all_fingerprints()  # cross-session dedup

    try:
        # Launch browser
        from main import _launch_browser_session
        try:
            pw_instance, context, page, attached_browser = _launch_browser_session(config)
        except RuntimeError as exc:
            _fail_search(session_id, str(exc))
            return

        if not attached_browser:
            try:
                page.goto(
                    config.indeed_url,
                    timeout=config.page_load_timeout,
                    wait_until="domcontentloaded",
                )
            except Exception as exc:
                logger.warning("Initial navigation error: %s", exc)

        pw_provider = IndeedPlaywrightProvider(
            page=page,
            request_delay=config.request_delay_seconds,
            page_load_timeout=config.page_load_timeout,
            login_wait_seconds=config.login_wait_seconds,
            max_retries=config.max_retries,
            manual_verification_handler=_wait_for_manual_verification_resume,
            verification_resolved_handler=_mark_manual_verification_resolved,
        )

        summary = ProviderSummary(provider_name="indeed_playwright", enabled=True)
        raw_count = 0

        for idx, title in enumerate(titles):
            if _finish_cancelled_search_if_requested(
                session_id, summary, raw_count, all_records, config
            ):
                return

            with _search_lock:
                _search_state["current_title"] = title
                _search_state["current_index"] = idx + 1

            from services.providers.base_provider import ProviderStatus
            result = pw_provider.search_title(title, config)
            if _finish_cancelled_search_if_requested(
                session_id, summary, raw_count, all_records, config
            ):
                return
            summary.titles_searched += 1

            if result.status == ProviderStatus.SUCCESS:
                summary.titles_succeeded += 1
                for rec in result.records:
                    raw_count += 1
                    is_dupe = rec.fingerprint in seen_fingerprints
                    if not is_dupe:
                        seen_fingerprints.add(rec.fingerprint)
                    all_records.append((rec, is_dupe))
                    with _search_lock:
                        if is_dupe:
                            _search_state["duplicates"] += 1
                        else:
                            _search_state["found"] += 1
            elif result.status == ProviderStatus.SUCCESS_EMPTY:
                summary.titles_empty += 1
            elif result.status == ProviderStatus.UNAVAILABLE:
                summary.titles_unavailable += 1
                if pw_provider.blocked_detail:
                    summary.titles_blocked += 1
                detail = result.error_detail or "Provider unavailable."
                summary.errors.append(f"'{title}': {detail}")
                db.add_error(session_id, title, detail)
                break
            elif result.status == ProviderStatus.FAILED:
                summary.titles_failed += 1
                db.add_error(session_id, title, result.error_detail or "Failed")

            if not pw_provider.is_available:
                summary.titles_unavailable += 1
                if pw_provider.blocked_detail:
                    summary.titles_blocked += 1
                detail = pw_provider.blocked_detail or "Provider stopped."
                summary.errors.append(f"'{title}': {detail}")
                db.add_error(session_id, title, detail)
                break

            # Inter-title delay
            if idx < len(titles) - 1 and pw_provider.is_available:
                titles_done = idx + 1
                if config.inter_title_pause_every > 0 and titles_done % config.inter_title_pause_every == 0:
                    time.sleep(config.inter_title_long_pause)
                else:
                    time.sleep(config.request_delay_seconds)

        _finish_search(
            session_id,
            _search_completion_status(summary),
            summary,
            raw_count,
            all_records,
            config,
        )

    except Exception as exc:
        logger.error("Search thread error: %s", exc, exc_info=True)
        _fail_search(session_id, str(exc))
    finally:
        from main import _close_browser_session
        _close_browser_session(
            pw_instance,
            context,
            attached=attached_browser,
        )


def _finish_search(session_id, status, summary, raw_count, records_with_flags, config):
    from reports.report_generator import ReportGenerator
    from utils.file_utils import generate_output_filename
    from services.search_service import ProviderSummary

    db = get_db()
    unique_recs  = [(r, f) for r, f in records_with_flags if not f]
    dupe_count   = sum(1 for _, f in records_with_flags if f)

    # Persist to DB
    inserted = 0
    for rec, is_dupe in records_with_flags:
        d = rec.to_dict()
        job_dict = {
            "job_id":           d.get("job_id") or None,
            "fingerprint":      rec.fingerprint,
            "job_url":          d.get("job_url") or None,
            "title":            d.get("title") or None,
            "company":          d.get("company") or None,
            "location":         d.get("location") or None,
            "description":      d.get("description") or None,
            "salary":           d.get("salary") or None,
            "job_type":         d.get("job_type") or None,
            "work_mode":        d.get("work_mode") or None,
            "experience_level": d.get("experience_level") or None,
            "date_posted":      d.get("date_posted") or None,
            "date_found":       d.get("date_found"),
            "search_keyword":   d.get("search_keyword") or None,
            "source":           d.get("source", "indeed"),
            "application_status": "Not Applied",
            "is_duplicate":     int(is_dupe),
        }
        db.insert_job(session_id, job_dict)
        inserted += 1

    # Generate HTML report
    report_path_str = None
    try:
        from models.job import NormalisedJobRecord
        normed_unique: list[NormalisedJobRecord] = [r for r, f in records_with_flags if not f]
        prov_summary = ProviderSummary(
            provider_name="indeed_playwright",
            enabled=True,
            titles_searched=summary.titles_searched,
            titles_succeeded=summary.titles_succeeded,
            titles_empty=summary.titles_empty,
            titles_failed=summary.titles_failed,
            total_records=raw_count,
        )
        out_path = generate_output_filename(output_dir=config.output_dir)
        gen = ReportGenerator(config)
        gen.generate(
            unique_records=normed_unique,
            duplicate_count=dupe_count,
            total_raw_count=raw_count,
            provider_summaries=[prov_summary],
            output_path=out_path,
        )
        report_path_str = str(out_path)
    except Exception as exc:
        logger.error("Report generation failed: %s", exc)

    db.finish_session(
        session_id, status,
        titles_searched=summary.titles_searched,
        titles_succeeded=summary.titles_succeeded,
        titles_blocked=summary.titles_blocked,
        raw_records=raw_count,
        unique_records=len(unique_recs),
        duplicate_count=dupe_count,
        report_path=report_path_str,
    )

    with _search_lock:
        _search_state.update({
            "running": False,
            "status": status,
            "session_id": session_id,
            "error": summary.errors[-1] if summary.errors else None,
            "cancel_requested": False,
            "verification_required": False,
        })
        _verification_resume_event.clear()


def _fail_search(session_id, error_message):
    db = get_db()
    db.finish_session(session_id, "failed", error_message=error_message)
    with _search_lock:
        _search_state.update({
            "running": False,
            "status": "failed",
            "error": error_message,
            "cancel_requested": False,
            "verification_required": False,
        })
        _verification_resume_event.clear()


_FRONTEND_DIR = Path(__file__).resolve().parent / "static"


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_frontend(full_path: str):
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")

    frontend_root = _FRONTEND_DIR.resolve()
    index_path = frontend_root / "index.html"
    if not index_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Dashboard frontend is not built. Run `npm run build` in frontend/.",
        )

    requested_path = (frontend_root / full_path).resolve()
    try:
        requested_path.relative_to(frontend_root)
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found")

    if requested_path.is_file():
        return FileResponse(requested_path)
    if Path(full_path).suffix:
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(index_path)
