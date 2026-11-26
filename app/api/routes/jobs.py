from pathlib import Path

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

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


@router.get("/{job_id}/download")
def download_result(
    job_id: str,
    request: Request,
    format: str = Query(default="json", alias="format"),
) -> Response:
    result = request.app.state.job_service.get_result(job_id)
    job = request.app.state.job_service.get(job_id)
    safe_name = job["filename"]
    stem = Path(safe_name).stem
    if format == "txt":
        text = "\n\n".join(page["text"] for page in result["pages"])
        return PlainTextResponse(text, headers={"Content-Disposition": f'attachment; filename="{stem}.txt"'})
    if format == "markdown":
        text = "\n\n".join(
            f"# Page {page['page_number']}\n\n{page['text']}"
            for page in result["pages"]
        )
        return PlainTextResponse(
            text,
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="{stem}.md"'},
        )
    if format == "searchable_pdf":
        path = Path(request.app.state.settings.result_dir) / f"{job_id}.searchable.pdf"
        if path.is_file():
            return Response(
                path.read_bytes(),
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{stem}.pdf"'},
            )
    return JSONResponse(
        result,
        headers={"Content-Disposition": f'attachment; filename="{stem}.json"'},
    )
