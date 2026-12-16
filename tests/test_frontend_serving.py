from fastapi.testclient import TestClient

from api import main as api_main


def test_frontend_serves_files_and_spa_routes(monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text("<html>dashboard</html>", encoding="utf-8")
    asset_dir = tmp_path / "assets"
    asset_dir.mkdir()
    (asset_dir / "app.js").write_text("window.ready = true;", encoding="utf-8")
    monkeypatch.setattr(api_main, "_FRONTEND_DIR", tmp_path)

    client = TestClient(api_main.app)

    assert client.get("/").text == "<html>dashboard</html>"
    assert client.get("/jobs").text == "<html>dashboard</html>"
    assert client.get("/assets/app.js").text == "window.ready = true;"
    assert client.get("/assets/missing.js").status_code == 404


def test_frontend_does_not_expose_files_outside_build(monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text("<html>dashboard</html>", encoding="utf-8")
    monkeypatch.setattr(api_main, "_FRONTEND_DIR", tmp_path)

    response = TestClient(api_main.app).get("/%2e%2e/.env")

    assert response.status_code == 404


def test_unknown_api_route_does_not_fall_back_to_spa(monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text("<html>dashboard</html>", encoding="utf-8")
    monkeypatch.setattr(api_main, "_FRONTEND_DIR", tmp_path)

    response = TestClient(api_main.app).get("/api/not-a-route")

    assert response.status_code == 404
    assert response.json() == {"detail": "API endpoint not found"}
