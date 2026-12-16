from threading import Event, Thread

import pytest
from fastapi import HTTPException

from api import main as api_main
from config.settings import AppConfig


def test_concurrent_start_requests_reserve_only_one_search(monkeypatch):
    session_creation_started = Event()
    allow_session_creation = Event()

    class BlockingDatabase:
        def get_settings(self):
            return {
                "indeed_browser_search_enabled": 1,
                "indeed_written_authorization_confirmed": 1,
            }

        def create_session(self, *_args):
            session_creation_started.set()
            assert allow_session_creation.wait(timeout=5)
            return 101

    database = BlockingDatabase()
    monkeypatch.setattr(api_main, "get_db", lambda: database)
    monkeypatch.setattr(api_main, "load_config", lambda: AppConfig())
    body = api_main.SearchStartRequest(titles=["Python Developer"])
    first_result = []

    def start_first_search():
        first_result.append(
            api_main.start_search(body, api_main.BackgroundTasks())
        )

    thread = Thread(target=start_first_search)
    thread.start()
    try:
        assert session_creation_started.wait(timeout=5)

        with pytest.raises(HTTPException) as error:
            api_main.start_search(body, api_main.BackgroundTasks())

        assert error.value.status_code == 409
        allow_session_creation.set()
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert first_result[0]["session_id"] == 101
    finally:
        allow_session_creation.set()
        thread.join(timeout=5)
        with api_main._search_lock:
            api_main._search_state.update({
                "running": False,
                "session_id": None,
                "current_title": "",
                "current_index": 0,
                "total_titles": 0,
                "found": 0,
                "duplicates": 0,
                "status": "idle",
                "error": None,
                "elapsed_seconds": 0,
                "started_at": None,
                "cancel_requested": False,
            })
