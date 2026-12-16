import json

from api import main as api_main
from config.settings import AppConfig


def test_search_start_uses_selected_saved_configuration(monkeypatch):
    class FakeDatabase:
        created = None

        def get_settings(self):
            return {
                "browser_id": "chrome",
                "indeed_browser_search_enabled": 1,
                "indeed_written_authorization_confirmed": 1,
            }

        def get_search_config(self, config_id):
            assert config_id == 7
            return {
                "id": config_id,
                "selected_titles": json.dumps(["Python Developer", "Data Analyst"]),
                "experience_level": "entry_level",
                "job_type": "",
                "work_mode": "",
                "date_posted": "",
                "job_location": "Pune",
                "results_per_search": 12,
            }

        def create_session(self, config_id, titles_total):
            self.created = (config_id, titles_total)
            return 15

    database = FakeDatabase()
    monkeypatch.setattr(api_main, "get_db", lambda: database)
    monkeypatch.setattr(api_main, "load_config", lambda: AppConfig())
    request = api_main.SearchStartRequest(config_id=7)
    tasks = api_main.BackgroundTasks()

    try:
        result = api_main.start_search(request, tasks)

        assert result == {"session_id": 15, "titles_count": 2}
        assert database.created == (7, 2)
        assert tasks.tasks[0].args[1] == ["Python Developer", "Data Analyst"]
        config = tasks.tasks[0].args[2]
        assert config.job_location == "Pune"
        assert config.experience_levels == ["entry_level"]
        assert config.results_per_search == 12
    finally:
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
