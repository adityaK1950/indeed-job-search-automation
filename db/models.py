"""
Pydantic models for the database layer — used by the API for validation
and serialisation. These mirror the SQLite schema but are typed and
independently validatable.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class AppSettings(BaseModel):
    browser_id: str = "brave"
    browser_headless: bool = False
    indeed_url: str = "https://in.indeed.com/"
    results_per_search: int = Field(30, ge=1, le=100)
    request_delay_seconds: float = Field(4.0, ge=0.5, le=30.0)
    login_wait_seconds: int = Field(120, ge=10, le=600)
    inter_title_pause_every: int = Field(5, ge=1, le=25)
    inter_title_long_pause: float = Field(20.0, ge=5.0, le=120.0)
    output_dir: str = "output"
    report_title: str = "Indeed India Job Search"
    open_report_after_run: bool = False


class SearchConfig(BaseModel):
    id: Optional[int] = None
    name: str
    is_default: bool = False
    selected_titles: list[str] = Field(default_factory=list)
    experience_level: str = ""
    job_type: str = ""
    work_mode: str = ""
    date_posted: str = ""
    job_location: str = ""
    results_per_search: int = Field(30, ge=1, le=100)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class SearchSession(BaseModel):
    id: Optional[int] = None
    config_id: Optional[int] = None
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    status: str = "running"
    titles_total: int = 0
    titles_searched: int = 0
    titles_succeeded: int = 0
    titles_blocked: int = 0
    raw_records: int = 0
    unique_records: int = 0
    duplicate_count: int = 0
    report_path: Optional[str] = None
    error_message: Optional[str] = None
    provider: str = "indeed_playwright"


class JobRecord(BaseModel):
    id: Optional[int] = None
    session_id: int
    job_id: Optional[str] = None
    fingerprint: str
    job_url: Optional[str] = None
    title: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    salary: Optional[str] = None
    job_type: Optional[str] = None
    work_mode: Optional[str] = None
    experience_level: Optional[str] = None
    date_posted: Optional[str] = None
    date_found: Optional[str] = None
    search_keyword: Optional[str] = None
    source: str = "indeed"
    application_status: str = "Not Applied"
    is_duplicate: bool = False
