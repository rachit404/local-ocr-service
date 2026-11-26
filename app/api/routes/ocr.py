import uuid

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from app.core.errors import InvalidInputError, ResourceLimitError
from app.services.document_service import (
    media_type_for_bytes,
    open_uploaded_document,
    safe_filename,
    validate_document,
)
from app.services.storage import contained_path, remove_tree

router = APIRouter(prefix="/v1", tags=["ocr"])


@router.get("/engines")
def engines(request: Request) -> dict:
    settings = request.app.state.settings
    return {
        "engines": [
            {
                "engine_id": item.engine_id,
                "model_version": item.model_version,
                "available": item.available,
                "languages": list(item.languages),
                "supports_bounding_boxes": item.supports_bounding_boxes,
                "supports_confidence": item.supports_confidence,
                "language_selection": item.language_selection,
                "language_mode": item.language_mode,
            }
            for item in request.app.state.registry.capabilities()
        ],
        "limits": {
            "max_upload_bytes": settings.max_upload_bytes,
            "max_pages": settings.max_pages,
            "max_image_pixels": settings.max_image_pixels,
            "formats": ["json", "txt", "markdown", "searchable_pdf"],
            "page_range": True,
            "batch_limit": 10,
            "retention_hours": settings.retention_hours,
            "bind_address": settings.host,
        },
    }


@router.post("/ocr")
async def ocr(
    request: Request,
    file: UploadFile = File(...),
    engine: str = Form("rapidocr"),
    language: str = Form("en"),
    output_format: str = Form("json"),
    page_range: str | None = Form(None),
) -> Response:
    settings = request.app.state.settings
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise ResourceLimitError("upload exceeds configured size limit")
    media_type = media_type_for_bytes(data)
    if output_format not in {"json", "txt", "markdown", "searchable_pdf"}:
        raise InvalidInputError("unsupported output format")
    if page_range and media_type != "application/pdf":
        raise InvalidInputError("page ranges apply only to PDF documents")
    validate_document(data, media_type, settings, page_range)
    job_id = uuid.uuid4().hex
    filename = safe_filename(file.filename or "document", job_id)
    upload_dir = contained_path(settings.upload_dir, job_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    upload_path = contained_path(upload_dir, filename)
    job = None
    try:
        open_uploaded_document(upload_path, settings, data, file.filename)
        job = request.app.state.job_service.create(
            filename, media_type, len(data), engine, language, str(upload_path),
            output_format, page_range,
        )
        request.app.state.job_service.submit(job)
    except Exception:
        if job is not None:
            request.app.state.job_service.discard_unsubmitted(job.id)
        else:
            remove_tree(settings.upload_dir, upload_dir)
        raise
    return JSONResponse(
        {"job_id": job.id, "status": "QUEUED"},
        status_code=202,
    )


@router.post("/ocr/batch")
async def ocr_batch(
    request: Request,
    files: list[UploadFile] = File(...),
    engine: str = Form("rapidocr"),
    language: str = Form("en"),
    output_format: str = Form("json"),
) -> dict:
    if len(files) > 10:
        raise InvalidInputError("batch is limited to 10 files")
    if output_format not in {"json", "txt", "markdown", "searchable_pdf"}:
        raise InvalidInputError("unsupported output format")
    settings = request.app.state.settings
    staged = []
    staged_upload_dirs = []
    total_bytes = 0
    for file in files:
        data = await file.read(settings.max_upload_bytes + 1)
        total_bytes += len(data)
        if len(data) > settings.max_upload_bytes or total_bytes > settings.max_upload_bytes:
            raise ResourceLimitError("upload exceeds configured size limit")
        media_type = media_type_for_bytes(data)
        validate_document(data, media_type, settings)
        job_id = uuid.uuid4().hex
        filename = safe_filename(file.filename or "document", job_id)
        staged.append((job_id, filename, media_type, data, file.filename))

    accepted = []
    try:
        for job_id, filename, media_type, data, original_filename in staged:
            upload_dir = contained_path(settings.upload_dir, job_id)
            upload_dir.mkdir(parents=True, exist_ok=True)
            staged_upload_dirs.append(upload_dir)
            upload_path = contained_path(upload_dir, filename)
            open_uploaded_document(upload_path, settings, data, original_filename)
            job = request.app.state.job_service.create(
                filename, media_type, len(data), engine, language, str(upload_path),
                output_format,
            )
            accepted.append(job)
    except Exception:
        for job in accepted:
            request.app.state.job_service.discard_unsubmitted(job.id)
        accepted_ids = {job.id for job in accepted}
        for upload_dir in staged_upload_dirs:
            if not any(upload_dir.name == job_id for job_id in accepted_ids):
                remove_tree(settings.upload_dir, upload_dir)
        raise
    jobs = []
    try:
        for job in accepted:
            request.app.state.job_service.submit(job)
            jobs.append({"job_id": job.id, "status": "QUEUED"})
    except Exception:
        submitted_ids = {item["job_id"] for item in jobs}
        for job in accepted:
            if job.id in submitted_ids:
                request.app.state.job_service.cancel(job.id)
            else:
                request.app.state.job_service.discard_unsubmitted(job.id)
        raise
    return JSONResponse({"jobs": jobs}, status_code=202)
