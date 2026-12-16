import sqlite3

from fastapi.testclient import TestClient

from api import main as api_main
from config.settings import AppConfig
from db.database import Database


def test_authorization_switches_default_to_off_and_persist(monkeypatch):
    class FakeDatabase:
        settings = {
            "browser_id": "chrome",
            "indeed_browser_search_enabled": 0,
            "indeed_written_authorization_confirmed": 0,
        }

        def get_settings(self):
            return dict(self.settings)

        def update_settings(self, **updates):
            self.settings.update(updates)

    database = FakeDatabase()
    monkeypatch.setattr(api_main, "get_db", lambda: database)
    monkeypatch.setattr(api_main, "_system_default_browser_id", lambda: "edge")

    client = TestClient(api_main.app)
    initial = client.get("/api/settings")
    assert initial.status_code == 200
    assert initial.json()["indeed_browser_search_enabled"] is False
    assert initial.json()["indeed_written_authorization_confirmed"] is False

    saved = client.put(
        "/api/settings",
        json={
            "indeed_browser_search_enabled": True,
            "indeed_written_authorization_confirmed": True,
        },
    )
    assert saved.status_code == 200
    assert saved.json()["indeed_browser_search_enabled"] is True
    assert saved.json()["indeed_written_authorization_confirmed"] is True
    assert database.settings["indeed_browser_search_enabled"] == 1
    assert database.settings["indeed_written_authorization_confirmed"] == 1


def test_dashboard_search_authorization_comes_from_saved_toggles(tmp_path):
    database = Database(tmp_path / "settings.db")

    config = api_main._build_app_config(database)
    assert not config.indeed_playwright_authorized

    database.update_settings(
        indeed_browser_search_enabled=1,
        indeed_written_authorization_confirmed=1,
    )
    config = api_main._build_app_config(database)
    assert config.indeed_playwright_authorized

    database.update_settings(indeed_written_authorization_confirmed=0)
    config = api_main._build_app_config(database)
    assert not config.indeed_playwright_authorized


def test_existing_settings_table_gets_authorization_columns(tmp_path):
    database_path = tmp_path / "legacy.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE app_settings (id INTEGER PRIMARY KEY)")
        connection.execute("INSERT INTO app_settings (id) VALUES (1)")

    database = Database(database_path)
    settings = database.get_settings()

    assert settings["indeed_browser_search_enabled"] == 0
    assert settings["indeed_written_authorization_confirmed"] == 0
