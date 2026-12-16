-- Indeed Job Search Automation — SQLite schema
-- Version 1 — initial

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- ─────────────────────────────────────────────────────────────────────────────
-- Application settings (user preferences persisted through the UI)
-- Only one row ever exists (id=1). Upsert to update.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS app_settings (
    id                      INTEGER PRIMARY KEY CHECK (id = 1),
    browser_id              TEXT    NOT NULL DEFAULT 'system',
    browser_headless        INTEGER NOT NULL DEFAULT 0,
    indeed_url              TEXT    NOT NULL DEFAULT 'https://in.indeed.com/',
    results_per_search      INTEGER NOT NULL DEFAULT 30,
    request_delay_seconds   REAL    NOT NULL DEFAULT 4.0,
    login_wait_seconds      INTEGER NOT NULL DEFAULT 120,
    inter_title_pause_every INTEGER NOT NULL DEFAULT 5,
    inter_title_long_pause  REAL    NOT NULL DEFAULT 20.0,
    output_dir              TEXT    NOT NULL DEFAULT 'output',
    report_title            TEXT    NOT NULL DEFAULT 'Indeed India Job Search',
    open_report_after_run   INTEGER NOT NULL DEFAULT 0,
    indeed_browser_search_enabled INTEGER NOT NULL DEFAULT 0,
    indeed_written_authorization_confirmed INTEGER NOT NULL DEFAULT 0,
    updated_at              TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Insert default row if not present
INSERT OR IGNORE INTO app_settings (id) VALUES (1);

-- ─────────────────────────────────────────────────────────────────────────────
-- Search configurations (named sets of titles + filters)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS search_configs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL UNIQUE,
    is_default      INTEGER NOT NULL DEFAULT 0,
    -- selected titles stored as JSON array of strings
    selected_titles TEXT    NOT NULL DEFAULT '[]',
    -- filters
    experience_level TEXT   NOT NULL DEFAULT '',
    job_type        TEXT    NOT NULL DEFAULT '',
    work_mode       TEXT    NOT NULL DEFAULT '',
    date_posted     TEXT    NOT NULL DEFAULT '',
    job_location    TEXT    NOT NULL DEFAULT '',
    results_per_search INTEGER NOT NULL DEFAULT 30,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ─────────────────────────────────────────────────────────────────────────────
-- Search sessions — one row per python main.py run
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS search_sessions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    config_id       INTEGER REFERENCES search_configs(id),
    started_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    finished_at     TEXT,
    status          TEXT    NOT NULL DEFAULT 'running',
                    -- running | completed | partial | failed | cancelled
    titles_total    INTEGER NOT NULL DEFAULT 0,
    titles_searched INTEGER NOT NULL DEFAULT 0,
    titles_succeeded INTEGER NOT NULL DEFAULT 0,
    titles_blocked  INTEGER NOT NULL DEFAULT 0,
    raw_records     INTEGER NOT NULL DEFAULT 0,
    unique_records  INTEGER NOT NULL DEFAULT 0,
    duplicate_count INTEGER NOT NULL DEFAULT 0,
    report_path     TEXT,
    error_message   TEXT,
    provider        TEXT    NOT NULL DEFAULT 'indeed_playwright'
);

-- ─────────────────────────────────────────────────────────────────────────────
-- Job records — persisted across sessions
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      INTEGER NOT NULL REFERENCES search_sessions(id) ON DELETE CASCADE,
    job_id          TEXT,                   -- board-native ID (jk= param)
    fingerprint     TEXT    NOT NULL,       -- MD5 content hash for dedup
    job_url         TEXT,
    title           TEXT,
    company         TEXT,
    location        TEXT,
    description     TEXT,
    salary          TEXT,
    job_type        TEXT,
    work_mode       TEXT,
    experience_level TEXT,
    date_posted     TEXT,
    date_found      TEXT    NOT NULL DEFAULT (datetime('now')),
    search_keyword  TEXT,
    source          TEXT    NOT NULL DEFAULT 'indeed',
    application_status TEXT NOT NULL DEFAULT 'Not Applied',
    is_duplicate    INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_jobs_fingerprint  ON jobs (fingerprint);
CREATE INDEX IF NOT EXISTS idx_jobs_job_id       ON jobs (job_id);
CREATE INDEX IF NOT EXISTS idx_jobs_session      ON jobs (session_id);
CREATE INDEX IF NOT EXISTS idx_jobs_status       ON jobs (application_status);
CREATE INDEX IF NOT EXISTS idx_jobs_keyword      ON jobs (search_keyword);

-- ─────────────────────────────────────────────────────────────────────────────
-- Search errors — per-title errors within a session
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS search_errors (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL REFERENCES search_sessions(id) ON DELETE CASCADE,
    title       TEXT    NOT NULL,
    error       TEXT    NOT NULL,
    occurred_at TEXT    NOT NULL DEFAULT (datetime('now'))
);
