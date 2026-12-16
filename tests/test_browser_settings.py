from pathlib import Path

from fastapi.testclient import TestClient

from api import main as api_main
from services.browser_detector import BrowserInfo


def test_system_browser_setting_resolves_to_detected_default(monkeypatch):
    class FakeDatabase:
        def get_settings(self):
            return {"browser_id": "system"}

    default_browser = BrowserInfo(
        name="Microsoft Edge",
        browser_id="edge",
        executable=Path("msedge.exe"),
        detection_method="test",
        is_default=True,
    )
    monkeypatch.setattr(api_main, "get_db", FakeDatabase)
    monkeypatch.setattr(api_main, "detect_browsers", lambda: [default_browser])

    response = TestClient(api_main.app).get("/api/settings")

    assert response.status_code == 200
    assert response.json()["browser_id"] == "edge"
