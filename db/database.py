"""
SQLite database connection and schema management.

A single Database instance is shared across the FastAPI application via
the get_db() dependency. The database file defaults to data/app.db.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

logger = logging.getLogger(__name__)

_DEFAULT_DB_PATH = Path("data") / "app.db"
_SCHEMA_PATH = Path(__file__).parent / "schema.sql"


class Database:
    def __init__(self, db_path: str | Path = _DEFAULT_DB_PATH) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _init_schema(self) -> None:
        """Create tables and safely add settings columns to existing databases."""
        schema = _SCHEMA_PATH.read_text(encoding="utf-8")
        with self._connect() as conn:
            conn.executescript(schema)
            settings_columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(app_settings)").fetchall()
            }
            migrations = {
                "indeed_browser_search_enabled":
                    "INTEGER NOT NULL DEFAULT 0",
                "indeed_written_authorization_confirmed":
                    "INTEGER NOT NULL DEFAULT 0",
            }
            for name, definition in migrations.items():
                if name not in settings_columns:
                    conn.execute(
                        f"ALTER TABLE app_settings ADD COLUMN {name} {definition}"
                    )
        logger.debug("Database schema initialised at %s", self.path)

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # App settings
    # ------------------------------------------------------------------

    def get_settings(self) -> dict:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM app_settings WHERE id = 1").fetchone()
            return dict(row) if row else {}

    def update_settings(self, **kwargs) -> None:
        if not kwargs:
            return
        set_clause = ", ".join(f"{k} = ?" for k in kwargs)
        set_clause += ", updated_at = datetime('now')"
        vals = list(kwargs.values())
        with self._connect() as conn:
            conn.execute(
                f"UPDATE app_settings SET {set_clause} WHERE id = 1", vals
            )

    # ------------------------------------------------------------------
    # Search configurations
    # ------------------------------------------------------------------

    def list_search_configs(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM search_configs ORDER BY is_default DESC, name"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_search_config(self, config_id: int) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM search_configs WHERE id = ?", (config_id,)
            ).fetchone()
            return dict(row) if row else None

    def get_default_search_config(self) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM search_configs WHERE is_default = 1 LIMIT 1"
            ).fetchone()
            return dict(row) if row else None

    def upsert_search_config(self, name: str, **kwargs) -> int:
        import json
        # Ensure selected_titles is JSON string
        if "selected_titles" in kwargs and isinstance(kwargs["selected_titles"], list):
            kwargs["selected_titles"] = json.dumps(kwargs["selected_titles"])
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM search_configs WHERE name = ?", (name,)
            ).fetchone()
            if existing:
                set_clause = ", ".join(f"{k} = ?" for k in kwargs)
                set_clause += ", updated_at = datetime('now')"
                conn.execute(
                    f"UPDATE search_configs SET {set_clause} WHERE name = ?",
                    list(kwargs.values()) + [name],
                )
                return existing["id"]
            else:
                fields = ["name"] + list(kwargs.keys())
                placeholders = ", ".join("?" * len(fields))
                conn.execute(
                    f"INSERT INTO search_configs ({', '.join(fields)}) VALUES ({placeholders})",
                    [name] + list(kwargs.values()),
                )
                return conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    def delete_search_config(self, config_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE search_sessions SET config_id = NULL WHERE config_id = ?",
                (config_id,),
            )
            conn.execute("DELETE FROM search_configs WHERE id = ?", (config_id,))

    # ------------------------------------------------------------------
    # Search sessions
    # ------------------------------------------------------------------

    def create_session(self, config_id: int | None, titles_total: int, provider: str = "indeed_playwright") -> int:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO search_sessions
                   (config_id, titles_total, status, provider)
                   VALUES (?, ?, 'running', ?)""",
                (config_id, titles_total, provider),
            )
            return conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    def update_session(self, session_id: int, **kwargs) -> None:
        if not kwargs:
            return
        set_clause = ", ".join(f"{k} = ?" for k in kwargs)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE search_sessions SET {set_clause} WHERE id = ?",
                list(kwargs.values()) + [session_id],
            )

    def finish_session(self, session_id: int, status: str, **kwargs) -> None:
        kwargs["status"] = status
        kwargs["finished_at"] = "datetime('now')"
        set_parts = []
        vals = []
        for k, v in kwargs.items():
            if v == "datetime('now')":
                set_parts.append(f"{k} = datetime('now')")
            else:
                set_parts.append(f"{k} = ?")
                vals.append(v)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE search_sessions SET {', '.join(set_parts)} WHERE id = ?",
                vals + [session_id],
            )

    def get_session(self, session_id: int) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM search_sessions WHERE id = ?", (session_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_sessions(self, limit: int = 20) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM search_sessions ORDER BY started_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Jobs
    # ------------------------------------------------------------------

    def insert_job(self, session_id: int, job: dict) -> int:
        fields = ["session_id"] + list(job.keys())
        placeholders = ", ".join("?" * len(fields))
        vals = [session_id] + list(job.values())
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO jobs ({', '.join(fields)}) VALUES ({placeholders})",
                vals,
            )
            return conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    def bulk_insert_jobs(self, session_id: int, jobs: list[dict]) -> int:
        if not jobs:
            return 0
        inserted = 0
        for job in jobs:
            try:
                self.insert_job(session_id, job)
                inserted += 1
            except Exception as exc:
                logger.warning("Failed to insert job: %s", exc)
        return inserted

    def get_all_fingerprints(self) -> set[str]:
        """Return all known fingerprints for cross-session deduplication."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT fingerprint FROM jobs WHERE is_duplicate = 0"
            ).fetchall()
            return {r["fingerprint"] for r in rows}

    def list_jobs(
        self,
        session_id: int | None = None,
        keyword: str | None = None,
        status: str | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> list[dict]:
        where, vals = ["is_duplicate = 0"], []
        if session_id is not None:
            where.append("session_id = ?"); vals.append(session_id)
        if keyword:
            where.append("(title LIKE ? OR company LIKE ? OR location LIKE ?)")
            vals += [f"%{keyword}%"] * 3
        if status:
            where.append("application_status = ?"); vals.append(status)
        where_sql = " AND ".join(where)
        vals += [limit, offset]
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM jobs WHERE {where_sql} ORDER BY date_found DESC LIMIT ? OFFSET ?",
                vals,
            ).fetchall()
            return [dict(r) for r in rows]

    def count_jobs(
        self,
        session_id: int | None = None,
        status: str | None = None,
        is_duplicate: int | None = None,
    ) -> int:
        where, vals = [], []
        if session_id is not None:
            where.append("session_id = ?"); vals.append(session_id)
        if status:
            where.append("application_status = ?"); vals.append(status)
        if is_duplicate is not None:
            where.append("is_duplicate = ?"); vals.append(is_duplicate)
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        with self._connect() as conn:
            row = conn.execute(f"SELECT COUNT(*) FROM jobs {where_sql}", vals).fetchone()
            return row[0]

    def update_job_status(self, job_id: int, status: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET application_status = ?, updated_at = datetime('now') WHERE id = ?",
                (status, job_id),
            )

    def get_job(self, job_id: int) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    # Search errors
    # ------------------------------------------------------------------

    def add_error(self, session_id: int, title: str, error: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO search_errors (session_id, title, error) VALUES (?, ?, ?)",
                (session_id, title, error),
            )

    def get_session_errors(self, session_id: int) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM search_errors WHERE session_id = ? ORDER BY occurred_at",
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Dashboard stats
    # ------------------------------------------------------------------

    def get_dashboard_stats(self) -> dict:
        with self._connect() as conn:
            total_jobs   = conn.execute("SELECT COUNT(*) FROM jobs WHERE is_duplicate=0").fetchone()[0]
            applied      = conn.execute("SELECT COUNT(*) FROM jobs WHERE application_status='Applied'").fetchone()[0]
            saved        = conn.execute("SELECT COUNT(*) FROM jobs WHERE application_status='Saved'").fetchone()[0]
            duplicates   = conn.execute("SELECT COUNT(*) FROM jobs WHERE is_duplicate=1").fetchone()[0]
            last_session = conn.execute(
                "SELECT * FROM search_sessions ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
            new_jobs_last = 0
            if last_session:
                new_jobs_last = conn.execute(
                    "SELECT COUNT(*) FROM jobs WHERE session_id=? AND is_duplicate=0",
                    (last_session["id"],),
                ).fetchone()[0]
            return {
                "total_jobs":    total_jobs,
                "new_jobs":      new_jobs_last,
                "applied":       applied,
                "saved":         saved,
                "duplicates":    duplicates,
                "last_session":  dict(last_session) if last_session else None,
            }


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------

_db_instance: Database | None = None

def get_db() -> Database:
    global _db_instance
    if _db_instance is None:
        import os
        db_path = os.environ.get("DB_PATH", str(_DEFAULT_DB_PATH))
        _db_instance = Database(db_path)
    return _db_instance
