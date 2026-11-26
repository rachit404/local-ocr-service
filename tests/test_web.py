import io
import time

import fitz
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def isolated_settings(tmp_path: object) -> Settings:
    return Settings(
        data_dir=tmp_path,
        upload_dir=tmp_path / "uploads",
        temp_dir=tmp_path / "temp",
        result_dir=tmp_path / "results",
        model_dir=tmp_path / "models",
        database_path=tmp_path / "jobs.sqlite3",
    )


def test_homepage_and_pages_render(tmp_path):
    app = create_app(isolated_settings(tmp_path))
    with TestClient(app) as client:
        home = client.get("/")
        jobs = client.get("/jobs")
        settings = client.get("/settings")
    assert home.status_code == 200
    assert "Document workspace" in home.text
    assert jobs.status_code == 200
    assert "Job history" in jobs.text
    assert settings.status_code == 200
    assert "Service settings" in settings.text


def test_static_assets_are_available(tmp_path):
    app = create_app(isolated_settings(tmp_path))
    with TestClient(app) as client:
        css = client.get("/static/css/style.css")
        javascript = client.get("/static/js/app.js")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]
    assert javascript.status_code == 200
    assert javascript.headers["content-type"].startswith("text/javascript")


def test_ui_uploads_digital_pdf_and_exposes_result(tmp_path):
    pdf_path = tmp_path / "synthetic-ui.pdf"
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Synthetic authorized document 12345")
    pdf.save(pdf_path)
    pdf.close()

    app = create_app(isolated_settings(tmp_path))
    with TestClient(app) as client:
        upload = client.post(
            "/v1/ocr",
            files={"file": ("synthetic-ui.pdf", pdf_path.read_bytes(), "application/pdf")},
        )
        assert upload.status_code == 202
        job_id = upload.json()["job_id"]
        deadline = time.monotonic() + 5
        status = client.get(f"/v1/jobs/{job_id}")
        while status.json()["status"] in {"QUEUED", "PROCESSING"} and time.monotonic() < deadline:
            time.sleep(0.01)
            status = client.get(f"/v1/jobs/{job_id}")
        assert status.json()["status"] == "COMPLETED"
        result = client.get(f"/v1/jobs/{job_id}/result")
        page_view = client.get(f"/results/{job_id}")
        download = client.get(f"/v1/jobs/{job_id}/download?format=txt")
        deletion = client.delete(f"/v1/jobs/{job_id}")

    assert status.status_code == 200
    assert status.json()["status"] == "COMPLETED"
    assert result.status_code == 200
    assert "Synthetic authorized document" in result.text
    assert page_view.status_code == 200
    assert job_id in page_view.text
    assert download.status_code == 200
    assert "text/plain" in download.headers["content-type"]
    assert deletion.status_code == 204


def test_invalid_ui_upload_is_rejected(tmp_path):
    app = create_app(isolated_settings(tmp_path))
    with TestClient(app) as client:
        response = client.post(
            "/v1/ocr",
            files={"file": ("unknown.bin", io.BytesIO(b"not a document"), "application/octet-stream")},
        )
    assert response.status_code == 415


def test_job_list_contract_matches_dashboard(tmp_path):
    app = create_app(isolated_settings(tmp_path))
    with TestClient(app) as client:
        response = client.get("/v1/jobs")
    assert response.status_code == 200
    assert set(response.json()) == {"jobs"}
