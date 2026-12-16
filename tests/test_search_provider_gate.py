from fastapi.testclient import TestClient

from api import main as api_main
from config.settings import AppConfig


def test_search_refuses_unauthorized_provider_by_default(monkeypatch):
    class FakeDatabase:
        def get_settings(self):
            return {}

        def create_session(self, *_args):
            raise AssertionError("A disabled provider must not create a session")

    monkeypatch.setattr(api_main, "get_db", FakeDatabase)
    monkeypatch.setattr(api_main, "load_config", lambda: AppConfig())

    response = TestClient(api_main.app).post(
        "/api/search/start",
        json={"titles": ["Python Developer"]},
    )

    assert response.status_code == 503
    assert "written authorization is confirmed" in response.json()["detail"]
