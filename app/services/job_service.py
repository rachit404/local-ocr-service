import json
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from app.core.errors import (
    InvalidInputError,
    JobBusyError,
    JobNotFoundError,
    ResourceLimitError,
)
from app.domain.models import JobStatus
from app.persistence.models import Job
from app.services.storage import contained_path, remove_file, remove_tree


class JobService:
    def __init__(self, settings, session_factory, ocr_service) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.ocr_service = ocr_service
        self.executor = ThreadPoolExecutor(
            max_workers=settings.worker_count,
            thread_name_prefix="ocr-worker",
        )
        self._capacity = threading.BoundedSemaphore(
            settings.worker_count + settings.queue_capacity
        )
        self._lock = threading.Lock()
        self._futures: dict[str, Future] = {}
        self._cancellations: dict[str, threading.Event] = {}
        self._closed = False

    def create(
        self,
        source_filename: str,
        media_type: str,
        size_bytes: int,
        engine: str,
        language: str,
        input_path: str,
        output_format: str = "json",
        page_range: str | None = None,
    ) -> Job:
        input_file = Path(input_path).resolve()
        if (
            not input_file.is_relative_to(self.settings.upload_dir.resolve())
            or not input_file.is_file()
        ):
            raise InvalidInputError("uploaded document is not available")
        job_id = str(uuid.uuid4())
        with self.session_factory() as session:
            job = Job(
                id=job_id,
                status=JobStatus.QUEUED.value,
                safe_filename=source_filename,
                media_type=media_type,
                size_bytes=size_bytes,
                engine=engine,
                language=language,
                input_path=input_path,
                output_format=output_format,
                page_range=page_range,
                progress=0,
            )
            session.add(job)
            session.commit()
            session.refresh(job)
            return job

    def submit(self, job: Job) -> str:
        if self._closed:
            raise ResourceLimitError("service is shutting down")
        if not self._capacity.acquire(blocking=False):
            raise ResourceLimitError("job queue capacity reached")
        cancellation = threading.Event()
        try:
            with self._lock:
                future = self.executor.submit(self._run, job.id, cancellation)
                self._futures[job.id] = future
                self._cancellations[job.id] = cancellation
        except RuntimeError as exc:
            self._capacity.release()
            raise ResourceLimitError("job queue is unavailable") from exc
        return job.id

    def _run(self, job_id: str, cancellation: threading.Event) -> None:
        try:
            with self.session_factory() as session:
                job = session.get(Job, job_id)
                if job is None:
                    return
                if job.status != JobStatus.QUEUED.value:
                    cancelled_input = (
                        job.input_path if job.status == JobStatus.CANCELLED.value else None
                    )
                    if cancelled_input:
                        self._cleanup_temporary(job_id)
                        remove_file(self.settings.upload_dir, Path(cancelled_input))
                    return
                job.status = JobStatus.PROCESSING.value
                job.updated_at = datetime.now(UTC)
                session.commit()
                job_data = {
                    "input_path": job.input_path,
                    "media_type": job.media_type,
                    "filename": job.safe_filename,
                    "size_bytes": job.size_bytes,
                    "engine": job.engine,
                    "language": job.language,
                    "output_format": job.output_format,
                    "page_range": job.page_range,
                }

            def update_progress(completed: int, total: int) -> None:
                percent = int(completed * 100 / max(total, 1))
                with self.session_factory() as session:
                    current = session.get(Job, job_id)
                    if current and current.status == JobStatus.PROCESSING.value:
                        current.progress = percent
                        current.updated_at = datetime.now(UTC)
                        session.commit()

            result = self.ocr_service.process(
                job_id=job_id,
                input_path=job_data["input_path"],
                media_type=job_data["media_type"],
                safe_filename=job_data["filename"],
                size_bytes=job_data["size_bytes"],
                engine_id=job_data["engine"],
                language=job_data["language"],
                output_format=job_data["output_format"],
                page_range=job_data["page_range"],
                cancelled=cancellation.is_set,
                progress=update_progress,
                deadline=time.monotonic() + self.settings.job_timeout_seconds,
            )
            if cancellation.is_set():
                self._mark_cancelled(job_id, job_data["input_path"])
                return

            result_path = contained_path(
                self.settings.result_dir, f"{job_id}.json"
            )
            result_path.parent.mkdir(parents=True, exist_ok=True)
            result_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
            with self.session_factory() as session:
                current = session.get(Job, job_id)
                if current is None or current.status != JobStatus.PROCESSING.value:
                    remove_file(self.settings.result_dir, result_path)
                    was_cancelled = (
                        current is not None
                        and current.status == JobStatus.CANCELLED.value
                    )
                    input_path = job_data["input_path"] if was_cancelled else None
                else:
                    was_cancelled = False
                    input_path = None
                    current.status = JobStatus.COMPLETED.value
                    current.progress = 100
                    current.result_path = str(result_path)
                    current.completed_at = datetime.now(UTC)
                    current.updated_at = datetime.now(UTC)
                    session.commit()
            if was_cancelled:
                self._mark_cancelled(job_id, input_path)
                return
            if current is None or current.status != JobStatus.PROCESSING.value:
                return
        except Exception as exc:  # noqa: BLE001 - worker must persist processing failures
            remove_file(self.settings.result_dir, self.settings.result_dir / f"{job_id}.json")
            remove_file(
                self.settings.result_dir,
                self.settings.result_dir / f"{job_id}.searchable.pdf",
            )
            if cancellation.is_set() or getattr(exc, "code", None) == "cancelled":
                self._mark_cancelled(job_id)
            else:
                code = getattr(exc, "code", "processing_failed")
                with self.session_factory() as session:
                    current = session.get(Job, job_id)
                    if current and current.status != JobStatus.CANCELLED.value:
                        current.status = JobStatus.FAILED.value
                        current.error_code = code
                        current.updated_at = datetime.now(UTC)
                        session.commit()
        finally:
            with self._lock:
                self._futures.pop(job_id, None)
                self._cancellations.pop(job_id, None)
            self._capacity.release()

    def _mark_cancelled(self, job_id: str, input_path: str | None = None) -> None:
        with self.session_factory() as session:
            current = session.get(Job, job_id)
            if current:
                current.status = JobStatus.CANCELLED.value
                current.error_code = "cancelled"
                current.updated_at = datetime.now(UTC)
                input_path = input_path or current.input_path
                session.commit()
        self._cleanup_temporary(job_id)
        if input_path:
            remove_file(self.settings.upload_dir, Path(input_path))
        remove_file(self.settings.result_dir, self.settings.result_dir / f"{job_id}.json")
        remove_file(
            self.settings.result_dir,
            self.settings.result_dir / f"{job_id}.searchable.pdf",
        )

    def _cleanup_temporary(self, job_id: str) -> None:
        remove_tree(self.settings.temp_dir, self.settings.temp_dir / job_id)
        remove_file(self.settings.temp_dir, self.settings.temp_dir / f"{job_id}.png")

    def get(self, job_id: str) -> dict:
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                raise JobNotFoundError("job was not found")
            return self._serialize_job(job)

    @staticmethod
    def _serialize_job(job: Job) -> dict:
        return {
            "job_id": job.id,
            "status": job.status,
            "filename": job.safe_filename,
            "engine": job.engine,
            "language": job.language,
            "output_format": job.output_format,
            "progress": job.progress,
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
            return [self._serialize_job(job) for job in jobs]

    def get_result(self, job_id: str) -> dict:
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                raise JobNotFoundError("job was not found")
            if job.status != JobStatus.COMPLETED.value or not job.result_path:
                raise JobNotFoundError("job result is not available")
            path = Path(job.result_path)
            allowed = self.settings.result_dir.resolve()
            resolved = path.resolve()
            if not resolved.is_relative_to(allowed) or not resolved.is_file():
                raise JobNotFoundError("job result is not available")
            return json.loads(resolved.read_text(encoding="utf-8"))

    def source_path(self, job_id: str) -> tuple[Path, dict]:
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                raise JobNotFoundError("job was not found")
            path = Path(job.input_path)
            resolved = path.resolve()
            if not resolved.is_relative_to(self.settings.upload_dir.resolve()) or not resolved.is_file():
                raise JobNotFoundError("source document is not available")
            return resolved, self._serialize_job(job)

    def cancel(self, job_id: str) -> dict:
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                raise JobNotFoundError("job was not found")
            if job.status not in {JobStatus.QUEUED.value, JobStatus.PROCESSING.value}:
                return self._serialize_job(job)
            was_queued = job.status == JobStatus.QUEUED.value
            job.status = JobStatus.CANCELLED.value
            job.error_code = "cancelled"
            job.updated_at = datetime.now(UTC)
            input_path = job.input_path
            session.commit()
        with self._lock:
            event = self._cancellations.get(job_id)
            future = self._futures.get(job_id)
            if event:
                event.set()
            if future and future.cancel():
                self._capacity.release()
                self._futures.pop(job_id, None)
                self._cancellations.pop(job_id, None)
                remove_file(self.settings.upload_dir, Path(input_path))
                self._cleanup_temporary(job_id)
            elif was_queued and not future:
                remove_file(self.settings.upload_dir, Path(input_path))
                self._cleanup_temporary(job_id)
        return self.get(job_id)

    def discard_unsubmitted(self, job_id: str) -> None:
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                return
            input_path = Path(job.input_path)
            session.delete(job)
            session.commit()
        remove_file(self.settings.upload_dir, input_path)
        self._cleanup_temporary(job_id)

    def delete(self, job_id: str) -> None:
        with self._lock:
            future = self._futures.get(job_id)
            if future and not future.done():
                raise JobBusyError("wait for the cancelled job to stop before deleting it")
        with self.session_factory() as session:
            job = session.get(Job, job_id)
            if job is None:
                raise JobNotFoundError("job was not found")
            if job.status in {JobStatus.QUEUED.value, JobStatus.PROCESSING.value}:
                raise JobBusyError("cancel the active job before deleting it")
            input_path = Path(job.input_path)
            result_path = Path(job.result_path) if job.result_path else None
            session.delete(job)
            session.commit()
        remove_file(self.settings.upload_dir, input_path)
        if result_path:
            remove_file(self.settings.result_dir, result_path)
        self._cleanup_temporary(job_id)
        remove_file(
            self.settings.result_dir,
            self.settings.result_dir / f"{job_id}.searchable.pdf",
        )

    def shutdown(self) -> None:
        self._closed = True
        with self._lock:
            items = list(self._futures.items())
            events = dict(self._cancellations)
            for job_id, future in items:
                if future.cancel():
                    self._futures.pop(job_id, None)
                    self._cancellations.pop(job_id, None)
                    self._capacity.release()
                    self._mark_cancelled(job_id)
                else:
                    events[job_id].set()
        self.executor.shutdown(wait=True, cancel_futures=True)
