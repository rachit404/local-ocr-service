from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response

from app.core.errors import InvalidInputError
from app.services.document_service import (
    media_type_for_bytes,
    open_uploaded_document,
    safe_filename,
)

router = APIRouter(prefix="/v1", tags=["ocr"])


@router.get("/engines")
def engines(request: Request) -> dict:
    return {
        "engines": [
            {
                "engine_id": item.engine_id,
                "model_version": item.model_version,
                "available": item.available,
                "languages": list(item.languages),
                "supports_bounding_boxes": item.supports_bounding_boxes,
                "supports_confidence": item.supports_confidence,
            }
            for item in request.app.state.registry.capabilities()
        ]
    }


@router.post("/ocr")
async def ocr(
    request: Request,
    file: UploadFile = File(...),
    engine: str = Form("rapidocr"),
    language: str = Form("eng"),
    output_format: str = Form("json"),
    page_range: str | None = Form(None),
) -> Response:
    data = await file.read(request.app.state.settings.max_upload_bytes + 1)
    if len(data) > request.app.state.settings.max_upload_bytes:
        from app.core.errors import ResourceLimitError
        raise ResourceLimitError("upload exceeds configured size limit")
    media_type = media_type_for_bytes(data)
    if output_format not in {"json", "txt", "markdown", "searchable_pdf"}:
        raise InvalidInputError("unsupported output format")
    job_id = __import__("uuid").uuid4().hex
    filename = safe_filename(file.filename or "document", job_id)
    upload_path = request.app.state.settings.upload_dir / f"{job_id}_{filename}"
    open_uploaded_document(upload_path, request.app.state.settings, data)
    job = request.app.state.job_service.create(
        filename, media_type, len(data), engine, language, str(upload_path)
    )
    if len(data) <= 2 * 1024 * 1024:
        try:
            result = request.app.state.ocr_service.process(
                job_id=job.id,
                input_path=str(upload_path),
                media_type=media_type,
                safe_filename=filename,
                size_bytes=len(data),
                engine_id=engine,
                language=language,
                output_format=output_format,
                page_range=page_range,
            )
            result_path = request.app.state.settings.result_dir / f"{job.id}.json"
            result_path.parent.mkdir(parents=True, exist_ok=True)
            result_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
            with request.app.state.job_session() as session:
                from app.persistence.models import Job
                current = session.get(Job, job.id)
                current.status = "COMPLETED"
                current.result_path = str(result_path)
                current.completed_at = __import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc
                )
                session.commit()
            if output_format == "txt":
                text = "\n\n".join(page.text for page in result.pages)
                return PlainTextResponse(text)
            if output_format == "markdown":
                text = "\n\n".join(f"# Page {page.page_number}\n\n{page.text}" for page in result.pages)
                return PlainTextResponse(text, media_type="text/markdown")
            if output_format == "searchable_pdf":
                path = request.app.state.settings.result_dir / f"{job.id}.searchable.pdf"
                if path.is_file():
                    return Response(path.read_bytes(), media_type="application/pdf")
                raise InvalidInputError("searchable PDF was not produced")
            return Response(result.model_dump_json(indent=2), media_type="application/json")
        except Exception as exc:
            code = getattr(exc, "code", "processing_failed")
            with request.app.state.job_session() as session:
                from app.persistence.models import Job
                current = session.get(Job, job.id)
                current.status = "FAILED"
                current.error_code = code
                session.commit()
            raise
    request.app.state.job_service.submit(job, output_format, page_range)
    from fastapi import status
    return Response(
        content=f'{{"job_id":"{job.id}","status":"QUEUED"}}',
        status_code=status.HTTP_202_ACCEPTED,
        media_type="application/json",
    )


@router.post("/ocr/batch")
async def ocr_batch(
    request: Request,
    files: list[UploadFile] = File(...),
    engine: str = Form("rapidocr"),
    language: str = Form("eng"),
    output_format: str = Form("json"),
) -> dict:
    if len(files) > 10:
        raise InvalidInputError("batch is limited to 10 files")
    jobs = []
    for file in files:
        data = await file.read(request.app.state.settings.max_upload_bytes + 1)
        if len(data) > request.app.state.settings.max_upload_bytes:
            from app.core.errors import ResourceLimitError
            raise ResourceLimitError("upload exceeds configured size limit")
        media_type = media_type_for_bytes(data)
        import uuid
        job_id = uuid.uuid4().hex
        filename = safe_filename(file.filename or "document", job_id)
        upload_path = request.app.state.settings.upload_dir / f"{job_id}_{filename}"
        open_uploaded_document(upload_path, request.app.state.settings, data)
        job = request.app.state.job_service.create(
            filename, media_type, len(data), engine, language, str(upload_path)
        )
        request.app.state.job_service.submit(job, output_format)
        jobs.append({"job_id": job.id, "status": "QUEUED"})
    return {"jobs": jobs}
