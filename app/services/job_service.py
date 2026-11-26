import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from app.core.errors import JobNotFoundError, ResourceLimitError
from app.domain.models import JobStatus
from app.persistence.models import Job


class JobService:
    def __init__(self, settings, session_factory, ocr_service) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.ocr_service = ocr_service
        self.executor = ThreadPoolExecutor(
            max_workers=settings.worker_count,
            thread_name_prefix="ocr-worker",
        )

    def create(self, source_filename: str, media_type: str, size_bytes: int,
               engine: str, language: str, input_path: str) -> Job:
        job_id = str(uuid.uuid4())
        with self.session_factory() as session:
            count = session.query(Job).filter(Job.status.in_((
                JobStatus.QUEUED.value, JobStatus.PROCESSING.value
            ))).count()
            if count >= self.settings.queue_capacity:
                raise ResourceLimitError("job queue capacity reached")
            job = Job(
                id=job_id, status=JobStatus.QUEUED.value,
                safe_filename=source_filename, media_type=media_type,
                size_bytes=size_bytes, engine=engine, language=language,
                input_path=input_path,
            )
            session.add(job)
            session.commit()
            session.refresh(job)
            return job

    def submit(self, job: Job, output_format: str = "json", page_range: str | None = None) -> str:
        self.executor.submit(self._run, job.id, output_format, page_range)
        return job.id

    def _run(self, job_id: str, output_format: str, page_range: str | None) -> None:
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                return
            job.status = JobStatus.PROCESSING.value
            job.updated_at = datetime.now(UTC)
            session.commit()
        try:
            result = self.ocr_service.process(
                job_id=job_id,
                input_path=job.input_path,
                media_type=job.media_type,
                safe_filename=job.safe_filename,
                size_bytes=job.size_bytes,
                engine_id=job.engine,
                language=job.language,
                output_format=output_format,
                page_range=page_range,
            )
            result_path = Path(self.settings.result_dir) / f"{job_id}.json"
            result_path.parent.mkdir(parents=True, exist_ok=True)
            result_path.write_text(
                result.model_dump_json(indent=2),
                encoding="utf-8",
            )
            with self.session_factory() as session:
                current = session.get(Job, job_id)
                current.status = JobStatus.COMPLETED.value
                current.result_path = str(result_path)
                current.completed_at = datetime.now(UTC)
                current.updated_at = datetime.now(UTC)
                session.commit()
        except Exception as exc:  # noqa: BLE001 - worker must persist every processing failure
            code = getattr(exc, "code", "processing_failed")
            with self.session_factory() as session:
                current = session.get(Job, job_id)
                current.status = JobStatus.FAILED.value
                current.error_code = code
                current.updated_at = datetime.now(UTC)
                session.commit()

    def get(self, job_id: str) -> dict:
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                raise JobNotFoundError("job was not found")
            return {
                "job_id": job.id,
                "status": job.status,
                "filename": job.safe_filename,
                "engine": job.engine,
                "language": job.language,
                "created_at": job.created_at,
                "updated_at": job.updated_at,
                "completed_at": job.completed_at,
                "error_code": job.error_code,
            }

    def list(self, limit: int = 50) -> list[dict]:
        with self.session_factory() as session:
            jobs = (
                session.query(Job)
                .order_by(Job.created_at.desc())
                .limit(max(1, min(limit, 200)))
                .all()
            )
            return [
                {
                    "job_id": job.id,
                    "status": job.status,
                    "filename": job.safe_filename,
                    "engine": job.engine,
                    "language": job.language,
                    "created_at": job.created_at,
                    "updated_at": job.updated_at,
                    "completed_at": job.completed_at,
                    "error_code": job.error_code,
                }
                for job in jobs
            ]

    def get_result(self, job_id: str) -> dict:
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                raise JobNotFoundError("job was not found")
            if job.status != JobStatus.COMPLETED.value:
                raise JobNotFoundError("job result is not available")
            if not job.result_path:
                raise JobNotFoundError("job result is not available")
            path = Path(job.result_path)
            if not path.is_file():
                raise JobNotFoundError("job result is not available")
            import json
            return json.loads(path.read_text(encoding="utf-8"))

    def delete(self, job_id: str) -> None:
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                raise JobNotFoundError("job was not found")
            for path_text in (job.input_path, job.result_path):
                if path_text:
                    path = Path(path_text)
                    if path.is_file():
                        path.unlink()
            temp_dir = Path(self.settings.temp_dir) / job_id
            if temp_dir.is_dir():
                for child in temp_dir.iterdir():
                    if child.is_file():
                        child.unlink()
                temp_dir.rmdir()
            searchable = Path(self.settings.result_dir) / f"{job_id}.searchable.pdf"
            if searchable.is_file():
                searchable.unlink()
            session.delete(job)
            session.commit()
