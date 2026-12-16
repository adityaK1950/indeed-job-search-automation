"""Database package — SQLite persistence layer."""
from .database import Database, get_db
from .models import (
    SearchSession, JobRecord as DBJobRecord,
    SearchConfig, AppSettings,
)

__all__ = [
    "Database", "get_db",
    "SearchSession", "DBJobRecord",
    "SearchConfig", "AppSettings",
]
