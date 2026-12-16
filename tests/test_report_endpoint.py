from fastapi.testclient import TestClient

from api import main as api_main


def test_report_endpoint_serves_only_files_under_output_dir(monkeypatch, tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    (output_dir / "report.html").write_text("<html>report</html>", encoding="utf-8")
    (tmp_path / "private.html").write_text("<html>private</html>", encoding="utf-8")
    monkeypatch.setenv("OUTPUT_DIR", str(output_dir))

    client = TestClient(api_main.app)

    assert client.get("/api/reports/report.html").status_code == 200
    traversal = client.get("/api/reports/%2E%2E%5Cprivate.html")
    assert traversal.status_code == 404
