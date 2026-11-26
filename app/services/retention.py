from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.domain.models import JobStatus
from app.persistence.models import Job
from app.services.storage import remove_file, remove_tree


def cleanup_expired(settings, session_factory) -> int:
    cutoff = datetime.now(UTC) - timedelta(hours=settings.retention_hours)
    removed = 0
    with session_factory() as session:
        jobs = (
            session.query(Job)
            .filter(
                Job.created_at < cutoff,
                Job.status.notin_(
                    (JobStatus.QUEUED.value, JobStatus.PROCESSING.value)
                ),
            )
            .all()
        )
        for job in jobs:
            remove_file(settings.upload_dir, Path(job.input_path))
            if job.result_path:
                remove_file(settings.result_dir, Path(job.result_path))
            remove_tree(settings.temp_dir, settings.temp_dir / job.id)
            remove_file(settings.temp_dir, settings.temp_dir / f"{job.id}.png")
            remove_file(settings.result_dir, settings.result_dir / f"{job.id}.searchable.pdf")
            session.delete(job)
            removed += 1
        session.commit()
    return removed
