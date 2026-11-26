from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.persistence.models import Job


def cleanup_expired(settings, session_factory) -> int:
    cutoff = datetime.now(UTC) - timedelta(hours=settings.retention_hours)
    removed = 0
    with session_factory() as session:
        jobs = session.query(Job).filter(Job.created_at < cutoff).all()
        for job in jobs:
            for path_text in (job.input_path, job.result_path):
                if path_text:
                    path = Path(path_text)
                    if path.is_file():
                        path.unlink()
            temp_dir = settings.temp_dir / job.id
            if temp_dir.is_dir():
                for child in temp_dir.iterdir():
                    if child.is_file():
                        child.unlink()
                temp_dir.rmdir()
            searchable = settings.result_dir / f"{job.id}.searchable.pdf"
            if searchable.is_file():
                searchable.unlink()
            session.delete(job)
            removed += 1
        session.commit()
    return removed
