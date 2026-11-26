from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OCR_", env_file=".env", extra="ignore")
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"
    data_dir: Path = Path("data")
    upload_dir: Path = Path("data/uploads")
    temp_dir: Path = Path("data/temp")
    result_dir: Path = Path("data/results")
    model_dir: Path = Path("models")
    database_path: Path = Path("data/jobs.sqlite3")
    max_upload_bytes: int = Field(default=50 * 1024 * 1024, ge=1)
    max_pages: int = Field(default=500, ge=1)
    max_image_pixels: int = Field(default=40_000_000, ge=1)
    render_dpi: int = Field(default=200, ge=72, le=600)
    worker_count: int = Field(default=1, ge=1)
    queue_capacity: int = Field(default=20, ge=1)
    job_timeout_seconds: int = Field(default=1800, ge=1)
    retention_hours: int = Field(default=24, ge=1)
    default_engine: str = "rapidocr"
    enabled_engines: str = "rapidocr,tesseract"

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("invalid log level")
        return level

    @property
    def engine_ids(self) -> tuple[str, ...]:
        return tuple(part.strip().lower() for part in self.enabled_engines.split(",") if part.strip())
