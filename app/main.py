from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes.health import router as health_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.ocr import router as ocr_router
from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.engines.registry import EngineRegistry
from app.persistence.database import Base, create_database
from app.persistence.models import Job
from app.services.job_service import JobService
from app.services.ocr_service import OCRService
from app.web.routes import router as web_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    logger = configure_logging(settings.log_level)

    app = FastAPI(
        title="Local OCR Service",
        version="0.1.0",
        description="Privacy-first, self-hosted OCR with local engine adapters.",
    )
    app.state.settings = settings

    for directory in (
        settings.data_dir,
        settings.upload_dir,
        settings.temp_dir,
        settings.result_dir,
        settings.model_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    engine, session_factory = create_database(settings.database_path)
    app.state.database_engine = engine
    app.state.job_session = session_factory
    Base.metadata.create_all(engine)

    registry = EngineRegistry(settings.engine_ids)
    ocr_service = OCRService(settings, registry)
    job_service = JobService(settings, session_factory, ocr_service)
    app.state.registry = registry
    app.state.ocr_service = ocr_service
    app.state.job_service = job_service

    with session_factory() as session:
        stale = session.query(Job).filter(Job.status == "PROCESSING").all()
        for job in stale:
            job.status = "FAILED"
            job.error_code = "interrupted"
            job.updated_at = datetime.now(UTC)
        session.commit()

    app.include_router(health_router)
    app.include_router(ocr_router)
    app.include_router(jobs_router)
    static_dir = Path(__file__).resolve().parent / "web" / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    app.include_router(web_router)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        del request
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "message": exc.message},
        )

    @app.exception_handler(Exception)
    async def internal_error_handler(request: Request, exc: Exception) -> JSONResponse:
        del request
        logger.exception("Unhandled application error: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=500,
            content={"code": "internal_error", "message": "An unexpected error occurred"},
        )

    return app


app = create_app()
