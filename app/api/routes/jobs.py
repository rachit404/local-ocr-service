import math
from pathlib import Path
from urllib.parse import quote

import fitz
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from app.core.errors import InvalidInputError, JobNotFoundError, ResourceLimitError
from app.domain.models import OCRResult
from app.services.storage import contained_path

router = APIRouter(prefix="/v1/jobs", tags=["jobs"])


@router.get("")
def list_jobs(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> dict:
    return {"jobs": request.app.state.job_service.list(limit)}


@router.get("/{job_id}")
def status(job_id: str, request: Request) -> dict:
    return request.app.state.job_service.get(job_id)


@router.get("/{job_id}/result")
def result(job_id: str, request: Request) -> JSONResponse:
    return JSONResponse(request.app.state.job_service.get_result(job_id))


@router.delete("/{job_id}", status_code=204)
def delete(job_id: str, request: Request) -> None:
    request.app.state.job_service.delete(job_id)


@router.post("/{job_id}/cancel")
def cancel(job_id: str, request: Request) -> dict:
    return request.app.state.job_service.cancel(job_id)


@router.get("/{job_id}/source")
def source(
    job_id: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    scale: float = Query(default=1.0, ge=0.25, le=2.0),
) -> Response:
    path, job = request.app.state.job_service.source_path(job_id)
    if job["filename"].lower().endswith(".pdf"):
        try:
            with fitz.open(path) as document:
                if page > document.page_count:
                    raise InvalidInputError("page number is outside the document")
                rect = document[page - 1].rect
                rendered_pixels = (
                    math.ceil(rect.width * scale) * math.ceil(rect.height * scale)
                )
                if rendered_pixels > request.app.state.settings.max_image_pixels:
                    raise ResourceLimitError("page preview exceeds configured pixel limit")
                pixmap = document[page - 1].get_pixmap(
                    matrix=fitz.Matrix(scale, scale),
                    alpha=False,
                )
                return Response(pixmap.tobytes("png"), media_type="image/png")
        except fitz.FileDataError as exc:
            raise JobNotFoundError("source document is not available") from exc
    if page != 1:
        raise InvalidInputError("images contain only one page")
    media_type = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
        ".bmp": "image/bmp",
    }.get(Path(job["filename"]).suffix.lower())
    if not media_type:
        raise JobNotFoundError("source document is not available")
    return Response(path.read_bytes(), media_type=media_type)


@router.get("/{job_id}/download")
def download_result(
    job_id: str,
    request: Request,
    format: str = Query(default="json", alias="format"),
) -> Response:
    result = request.app.state.job_service.get_result(job_id)
    job = request.app.state.job_service.get(job_id)
    stem = Path(job["filename"]).stem
    download_name = quote(stem, safe="")
    if format == "txt":
        text = "\n\n".join(page["text"] for page in result["pages"])
        return PlainTextResponse(
            text,
            headers={"Content-Disposition": f'attachment; filename="{download_name}.txt"'},
        )
    if format == "markdown":
        text = "\n\n".join(
            f"# Page {page['page_number']}\n\n{page['text']}"
            for page in result["pages"]
        )
        return PlainTextResponse(
            text,
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="{download_name}.md"'},
        )
    if format == "searchable_pdf":
        path = contained_path(
            request.app.state.settings.result_dir, f"{job_id}.searchable.pdf"
        )
        if not path.is_file():
            source_path, _ = request.app.state.job_service.source_path(job_id)
            path = request.app.state.ocr_service.create_searchable_pdf(
                OCRResult.model_validate(result), str(source_path)
            )
        return Response(
            path.read_bytes(),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{download_name}.pdf"'},
        )
    if format != "json":
        raise InvalidInputError("unsupported download format")
    return JSONResponse(result, headers={
        "Content-Disposition": f'attachment; filename="{download_name}.json"'
    })
