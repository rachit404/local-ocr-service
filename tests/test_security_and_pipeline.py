import io

import fitz
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.core.errors import UnsupportedMediaError
from app.main import create_app
from app.services.document_service import media_type_for_bytes
from app.services.ocr_service import OCRService


def test_file_signature_rejects_unknown_content():
    try:
        media_type_for_bytes(b"not a document")
    except UnsupportedMediaError:
        return
    raise AssertionError("unsupported content was accepted")


def test_digital_pdf_native_text(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        upload_dir=tmp_path / "uploads",
        temp_dir=tmp_path / "temp",
        result_dir=tmp_path / "results",
        model_dir=tmp_path / "models",
        database_path=tmp_path / "jobs.sqlite3",
    )
    pdf_path = tmp_path / "digital.pdf"
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Authorized synthetic invoice 12345")
    pdf.save(pdf_path)
    pdf.close()

    class Registry:
        def get(self, engine_id):
            raise AssertionError("native text should not initialize OCR")

    service = OCRService(settings, Registry())
    service.process(
        "synthetic-job",
        str(pdf_path),
        "application/pdf",
        "safe.pdf",
        pdf_path.stat().st_size,
        "rapidocr",
    )


def test_generated_image_format_is_supported(tmp_path):
    path = tmp_path / "synthetic.png"
    Image.new("RGB", (40, 40), "white").save(path)
    assert media_type_for_bytes(path.read_bytes()) == "image/png"


def test_api_rejects_unknown_upload(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        upload_dir=tmp_path / "uploads",
        temp_dir=tmp_path / "temp",
        result_dir=tmp_path / "results",
        model_dir=tmp_path / "models",
        database_path=tmp_path / "jobs.sqlite3",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.post(
            "/v1/ocr",
            files={"file": ("unknown.bin", io.BytesIO(b"not-a-document"), "application/octet-stream")},
        )
    assert response.status_code == 415
