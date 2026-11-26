from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

router = APIRouter(include_in_schema=False)
WEB_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "index.html",
        {"active_page": "dashboard", "api_version": "0.1.0"},
    )


@router.get("/jobs", response_class=HTMLResponse)
async def jobs_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "jobs.html",
        {"active_page": "jobs", "api_version": "0.1.0"},
    )


@router.get("/results/{job_id}", response_class=HTMLResponse)
async def result_page(job_id: str, request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "results.html",
        {
            "active_page": "results",
            "api_version": "0.1.0",
            "job_id": job_id,
        },
    )


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "settings.html",
        {"active_page": "settings", "api_version": "0.1.0"},
    )
