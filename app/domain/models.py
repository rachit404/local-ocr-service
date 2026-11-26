from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class BoundingBox(BaseModel):
    x: float
    y: float
    width: float
    height: float
    unit: Literal["pixels"] = "pixels"


class TextBlock(BaseModel):
    text: str
    bounding_box: BoundingBox | None = None
    confidence: float | None = None
    order: int
    block_type: str | None = None


class PageResult(BaseModel):
    page_number: int
    width: float | None = None
    height: float | None = None
    text: str
    blocks: list[TextBlock] = Field(default_factory=list)
    method: Literal["native_text", "ocr"]
    warnings: list[str] = Field(default_factory=list)


class ProcessingMetadata(BaseModel):
    method: str
    engine: str
    model: str | None = None
    render_dpi: int | None = None
    elapsed_ms: int | None = None


class SourceMetadata(BaseModel):
    safe_filename: str
    media_type: str
    size_bytes: int


class DocumentMetadata(BaseModel):
    page_count: int
    width: float | None = None
    height: float | None = None


class OCRResult(BaseModel):
    schema_version: str = "1.0"
    job_id: str
    status: JobStatus
    source: SourceMetadata
    document: DocumentMetadata
    processing: ProcessingMetadata
    pages: list[PageResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    completed_at: datetime | None = None
