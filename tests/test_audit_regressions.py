import sqlite3
import threading
import time
from datetime import UTC, datetime

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.core.config import Settings
from app.core.errors import InvalidInputError, JobBusyError, ResourceLimitError
from app.domain.models import (
    DocumentMetadata,
    JobStatus,
    OCRResult,
    PageResult,
    ProcessingMetadata,
    SourceMetadata,
    TextBlock,
)
from app.engines.registry import EngineRegistry
from app.engines.tesseract import TesseractAdapter
from app.main import create_app
from app.persistence.database import Base, create_database
from app.services.document_service import parse_page_range
from app.services.job_service import JobService
from app.services.ocr_service import OCRService, has_usable_native_text
from app.services.storage import contained_path, remove_tree


def make_settings(tmp_path, **overrides):
    values = {
        "data_dir": tmp_path,
        "upload_dir": tmp_path / "uploads",
        "temp_dir": tmp_path / "temp",
        "result_dir": tmp_path / "results",
        "model_dir": tmp_path / "models",
        "database_path": tmp_path / "jobs.sqlite3",
    }
    values.update(overrides)
    return Settings(**values)


def test_page_range_rejects_reversed_and_out_of_bounds_values():
    assert parse_page_range("1,3-4", 5) == [0, 2, 3]
    with pytest.raises(InvalidInputError, match="page range"):
        parse_page_range("4-2", 5)
    with pytest.raises(InvalidInputError, match="page range"):
        parse_page_range("6", 5)


def test_pdf_page_pixel_limit_is_checked_before_ocr(tmp_path):
    settings = make_settings(tmp_path, max_image_pixels=100_000)
    pdf_path = tmp_path / "large-page.pdf"
    image_pdf = fitz.open()
    image_page = image_pdf.new_page(width=1000, height=1000)
    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 1, 1), 0)
    pixmap.clear_with(255)
    image_page.insert_image(image_page.rect, stream=pixmap.tobytes("png"))
    image_pdf.save(pdf_path)
    image_pdf.close()

    class Registry:
        def get(self, engine_id):
            raise AssertionError("pixel limit should stop processing before OCR")

    service = OCRService(settings, Registry())
    with pytest.raises(ResourceLimitError):
        service.process(
            "pixel-limit",
            str(pdf_path),
            "application/pdf",
            "large-page.pdf",
            pdf_path.stat().st_size,
            "rapidocr",
        )
    assert not (settings.temp_dir / "pixel-limit").exists()


def test_image_temp_files_are_removed_when_engine_fails(tmp_path):
    settings = make_settings(tmp_path)
    image_path = settings.upload_dir / "failure.png"
    settings.upload_dir.mkdir(parents=True)
    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 4, 4), 0)
    pixmap.clear_with(255)
    image_path.write_bytes(pixmap.tobytes("png"))

    class BrokenRegistry:
        def get(self, engine_id):
            raise RuntimeError("engine failure")

    service = OCRService(settings, BrokenRegistry())
    with pytest.raises(RuntimeError, match="engine failure"):
        service.process(
            "image-failure",
            str(image_path),
            "image/png",
            "failure.png",
            image_path.stat().st_size,
            "rapidocr",
        )
    assert not (settings.temp_dir / "image-failure").exists()


def test_scanned_page_text_is_not_accepted_as_native_text(tmp_path):
    pdf = fitz.open()
    scanned_page = pdf.new_page()
    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 100, 100), 0)
    pixmap.clear_with(255)
    scanned_page.insert_image(scanned_page.rect, stream=pixmap.tobytes("png"))
    assert not has_usable_native_text(scanned_page, "123")
    digital_page = pdf.new_page()
    digital_page.insert_text((72, 72), "Digital text 123")
    assert has_usable_native_text(digital_page, "Digital text 123")
    assert has_usable_native_text(digital_page, "5")
    pdf.close()


def test_pdf_page_range_returns_only_requested_source_pages(tmp_path):
    settings = make_settings(tmp_path)
    pdf_path = tmp_path / "three-pages.pdf"
    pdf = fitz.open()
    for text in ("First page", "Second page", "Third page"):
        page = pdf.new_page()
        page.insert_text((72, 72), text)
    pdf.save(pdf_path)
    pdf.close()

    class NativeOnlyRegistry:
        def get(self, engine_id):
            raise AssertionError("digital PDF pages should not invoke OCR")

    result = OCRService(settings, NativeOnlyRegistry()).process(
        "page-range",
        str(pdf_path),
        "application/pdf",
        "three-pages.pdf",
        pdf_path.stat().st_size,
        "rapidocr",
        page_range="2",
    )
    assert result.document.page_count == 3
    assert [page.page_number for page in result.pages] == [2]
    assert result.pages[0].text.strip() == "Second page"
    assert not (settings.temp_dir / "page-range").exists()


def test_tesseract_availability_does_not_recurse(monkeypatch):
    monkeypatch.setattr("app.engines.tesseract.shutil.which", lambda _: "tesseract.exe")
    monkeypatch.setattr(
        "app.engines.tesseract.pytesseract.get_languages",
        lambda config: ["eng", "osd"],
    )
    adapter = TesseractAdapter()
    assert adapter.is_available()
    assert adapter.languages() == ("eng",)


def test_rapidocr_reports_language_mode_as_non_selectable():
    capability = next(
        item for item in EngineRegistry(("rapidocr",)).capabilities()
        if item.engine_id == "rapidocr"
    )
    assert capability.languages == ("en", "ch")
    assert not capability.language_selection
    assert "not selectable" in capability.language_mode


def test_rapidocr_prefers_complete_configured_model_directory(tmp_path):
    from app.engines.rapidocr import RapidOCRAdapter

    for filename in RapidOCRAdapter._model_filenames.values():
        (tmp_path / filename).write_bytes(b"test artifact")
    adapter = RapidOCRAdapter(tmp_path)
    assert adapter._model_paths() == {
        key: tmp_path / filename
        for key, filename in RapidOCRAdapter._model_filenames.items()
    }


def test_storage_rejects_path_traversal(tmp_path):
    root = tmp_path / "storage"
    root.mkdir()
    with pytest.raises(InvalidInputError, match="storage path"):
        contained_path(root, "..", "outside.txt")
    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(InvalidInputError, match="storage path"):
        remove_tree(root, outside)


def test_old_database_migrates_new_job_fields(tmp_path):
    database_path = tmp_path / "old.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, status TEXT)")
    engine, _ = create_database(database_path)
    columns = {column["name"] for column in inspect(engine).get_columns("jobs")}
    engine.dispose()
    assert {"output_format", "page_range", "progress"} <= columns


def test_searchable_pdf_preserves_source_and_embeds_exact_ocr_text(tmp_path):
    settings = make_settings(tmp_path)
    settings.result_dir.mkdir(parents=True)
    source_path = tmp_path / "source.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Source marker")
    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 20, 20), 0)
    pixmap.clear_with(255)
    page.insert_image(fitz.Rect(100, 100, 300, 300), stream=pixmap.tobytes("png"))
    document.save(source_path)
    document.close()
    result = OCRResult(
        job_id="searchable-test",
        status=JobStatus.COMPLETED,
        source=SourceMetadata(
            safe_filename="source.pdf",
            media_type="application/pdf",
            size_bytes=source_path.stat().st_size,
        ),
        document=DocumentMetadata(page_count=1),
        processing=ProcessingMetadata(
            method="ocr", engine="rapidocr", render_dpi=200
        ),
        pages=[
            PageResult(
                page_number=1,
                width=612,
                height=792,
                text="Exact OCR 123",
                method="ocr",
                blocks=[
                    TextBlock(
                        text="Exact OCR 123",
                        bounding_box={"x": 200, "y": 200, "width": 500, "height": 80},
                        confidence=0.9,
                        order=0,
                    )
                ],
            )
        ],
        created_at=datetime.now(UTC),
    )
    service = OCRService(settings, EngineRegistry(()))
    output_path = service.create_searchable_pdf(result, str(source_path))
    with fitz.open(output_path) as output:
        assert output.page_count == 1
        assert output[0].get_images()
        text = output[0].get_text()
    assert "Source marker" in text
    assert "Exact OCR 123" in text
    assert list(settings.result_dir.glob("*.tmp.pdf")) == []


def test_searchable_pdf_download_uses_a_validated_result_path(tmp_path):
    settings = make_settings(tmp_path)
    pdf_path = tmp_path / "source-download.pdf"
    pdf = fitz.open()
    pdf.new_page().insert_text((72, 72), "Download source content")
    pdf.save(pdf_path)
    pdf.close()

    app = create_app(settings)
    with TestClient(app) as client:
        upload = client.post(
            "/v1/ocr",
            data={"output_format": "searchable_pdf"},
            files={"file": ("source-download.pdf", pdf_path.read_bytes(), "application/pdf")},
        )
        assert upload.status_code == 202
        job_id = upload.json()["job_id"]
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            status = client.get(f"/v1/jobs/{job_id}").json()
            if status["status"] not in {"QUEUED", "PROCESSING"}:
                break
            time.sleep(0.01)
        assert status["status"] == "COMPLETED"
        download = client.get(f"/v1/jobs/{job_id}/download?format=searchable_pdf")
    assert download.status_code == 200
    with fitz.open(stream=download.content, filetype="pdf") as output:
        assert "Download source content" in output[0].get_text()


def test_job_queue_is_bounded_and_cancel_cleanup_is_safe(tmp_path):
    settings = make_settings(tmp_path, worker_count=1, queue_capacity=1)
    settings.upload_dir.mkdir(parents=True)
    engine, session_factory = create_database(settings.database_path)
    Base.metadata.create_all(engine)
    started = threading.Event()
    release = threading.Event()

    class BlockingOCR:
        def process(self, **kwargs):
            settings.temp_dir.mkdir(parents=True, exist_ok=True)
            temporary_dir = settings.temp_dir / kwargs["job_id"]
            temporary_dir.mkdir()
            (temporary_dir / "page.png").write_bytes(b"temporary")
            started.set()
            release.wait(timeout=5)

    service = JobService(settings, session_factory, BlockingOCR())

    def create_job(filename):
        path = settings.upload_dir / filename
        path.write_bytes(b"synthetic")
        return service.create(
            filename, "image/png", 9, "rapidocr", "auto", str(path)
        )

    running = create_job("running.png")
    queued = create_job("queued.png")
    service.submit(running)
    assert started.wait(timeout=2)
    service.submit(queued)
    assert service.cancel(queued.id)["status"] == JobStatus.CANCELLED.value
    assert not (settings.upload_dir / "queued.png").exists()
    service.cancel(running.id)
    with pytest.raises(JobBusyError):
        service.delete(running.id)
    release.set()
    service.shutdown()
    assert not (settings.temp_dir / running.id).exists()
    service.delete(running.id)
    engine.dispose()


def test_cors_is_not_enabled_and_api_docs_remain_available(tmp_path):
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        response = client.options(
            "/v1/engines",
            headers={
                "Origin": "https://example.invalid",
                "Access-Control-Request-Method": "GET",
            },
        )
        cross_origin_mutation = client.post(
            "/v1/ocr",
            headers={"Origin": "https://example.invalid"},
        )
        docs = client.get("/docs")
        schema = client.get("/openapi.json")
    assert "access-control-allow-origin" not in response.headers
    assert cross_origin_mutation.status_code == 403
    assert cross_origin_mutation.json()["code"] == "cross_origin_request"
    assert docs.status_code == 200
    assert schema.status_code == 200
    same_origin_app = create_app(make_settings(tmp_path / "same-origin"))
    with TestClient(same_origin_app, base_url="http://127.0.0.1:8000") as client:
        same_origin_response = client.post(
            "/v1/ocr",
            headers={"Origin": "http://127.0.0.1:8000"},
        )
    assert same_origin_response.status_code == 422


def test_internal_error_does_not_log_or_return_exception_details(tmp_path, caplog):
    app = create_app(make_settings(tmp_path))

    def fail_with_sensitive_detail():
        raise RuntimeError("PRIVATE_PATH_SENTINEL")

    app.add_api_route("/internal-error-test", fail_with_sensitive_detail)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/internal-error-test")
    assert response.status_code == 500
    assert "PRIVATE_PATH_SENTINEL" not in response.text
    assert "PRIVATE_PATH_SENTINEL" not in caplog.text
