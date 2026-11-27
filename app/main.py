import asyncio
import ipaddress
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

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
from app.services.retention import cleanup_expired
from app.services.storage import remove_file, remove_tree
from app.web.routes import router as web_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    logger = configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        async def retention_loop() -> None:
            while True:
                await asyncio.sleep(3600)
                try:
                    await asyncio.to_thread(
                        cleanup_expired, settings, application.state.job_session
                    )
                except (AppError, OSError, SQLAlchemyError) as exc:
                    logger.error("Retention cleanup failed: %s", exc.__class__.__name__)

        cleanup_expired(settings, session_factory)
        task = asyncio.create_task(retention_loop())
        try:
            yield
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            await asyncio.to_thread(application.state.job_service.shutdown)
            await asyncio.to_thread(application.state.registry.cleanup)
            application.state.database_engine.dispose()

    app = FastAPI(
        title="Local OCR Service",
        version="0.1.0",
        description="Privacy-first, self-hosted OCR with local engine adapters.",
        lifespan=lifespan,
    )
    app.state.settings = settings

    @app.middleware("http")
    async def reject_cross_origin_mutations(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            host_header = request.headers.get("host", "")
            try:
                parsed_origin = urlsplit(origin)
                parsed_host = urlsplit(f"//{host_header}")
                request_host = parsed_host.hostname
                loopback_host = (
                    request_host == "localhost"
                    or (
                        request_host is not None
                        and ipaddress.ip_address(request_host).is_loopback
                    )
                )
                same_origin = (
                    parsed_origin.scheme == request.url.scheme
                    and parsed_origin.netloc.casefold() == host_header.casefold()
                )
            except ValueError:
                loopback_host = False
                same_origin = False
            if not (loopback_host and same_origin):
                return JSONResponse(
                    status_code=403,
                    content={
                        "code": "cross_origin_request",
                        "message": "Cross-origin changes are not allowed",
                    },
                )
        return await call_next(request)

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

    registry = EngineRegistry(settings.engine_ids, settings.model_dir)
    ocr_service = OCRService(settings, registry)
    job_service = JobService(settings, session_factory, ocr_service)
    app.state.registry = registry
    app.state.ocr_service = ocr_service
    app.state.job_service = job_service

    with session_factory() as session:
        stale = session.query(Job).filter(
            Job.status.in_(("PROCESSING", "QUEUED"))
        ).all()
        for job in stale:
            job.status = "FAILED"
            job.error_code = "interrupted"
            job.updated_at = datetime.now(UTC)
            remove_tree(settings.temp_dir, settings.temp_dir / job.id)
            remove_file(settings.temp_dir, settings.temp_dir / f"{job.id}.png")
            remove_file(settings.upload_dir, Path(job.input_path))
            if job.result_path:
                remove_file(settings.result_dir, Path(job.result_path))
            remove_file(settings.result_dir, settings.result_dir / f"{job.id}.json")
            remove_file(
                settings.result_dir, settings.result_dir / f"{job.id}.searchable.pdf"
            )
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
        logger.error("Unhandled application error: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=500,
            content={"code": "internal_error", "message": "An unexpected error occurred"},
        )

    return app


app = create_app()
