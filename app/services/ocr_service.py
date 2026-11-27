import math
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import fitz
from PIL import Image

from app.core.errors import InvalidInputError, JobTimeoutError, ResourceLimitError
from app.domain.models import (
    DocumentMetadata,
    JobStatus,
    OCRResult,
    PageResult,
    ProcessingMetadata,
    SourceMetadata,
    TextBlock,
)
from app.services.document_service import parse_page_range
from app.services.storage import contained_path, remove_file, remove_tree

ProgressCallback = Callable[[int, int], None]
CancellationCheck = Callable[[], bool]


def has_usable_native_text(page: fitz.Page, text: str) -> bool:
    if not text.strip() or "\ufffd" in text:
        return False
    alphanumeric_count = sum(character.isalnum() for character in text)
    page_area = max(float(page.rect.width * page.rect.height), 1.0)
    image_area = 0.0
    for image in page.get_images(full=True):
        for rect in page.get_image_rects(image[0]):
            clipped = rect & page.rect
            image_area += max(float(clipped.width), 0.0) * max(float(clipped.height), 0.0)
    image_coverage = min(image_area / page_area, 1.0)
    return not (image_coverage >= 0.8 and alphanumeric_count < 50)


class OCRService:
    def __init__(self, settings, registry) -> None:
        self.settings = settings
        self.registry = registry

    def process(
        self,
        job_id: str,
        input_path: str,
        media_type: str,
        safe_filename: str,
        size_bytes: int,
        engine_id: str,
        language: str = "eng",
        output_format: str = "json",
        page_range: str | None = None,
        cancelled: CancellationCheck | None = None,
        progress: ProgressCallback | None = None,
        deadline: float | None = None,
    ) -> OCRResult:
        started = time.monotonic()
        created = datetime.now(UTC)
        if media_type == "application/pdf":
            result = self._process_pdf(
                job_id, input_path, media_type, safe_filename, size_bytes,
                engine_id, language, created, page_range, cancelled, progress, deadline,
            )
        else:
            if page_range:
                raise InvalidInputError("page ranges apply only to PDF documents")
            result = self._process_image(
                job_id, input_path, media_type, safe_filename, size_bytes,
                engine_id, language, created, cancelled, progress, deadline,
            )
        if output_format == "searchable_pdf":
            self._check_work(cancelled, deadline)
            self.create_searchable_pdf(
                result, input_path, cancelled=cancelled, deadline=deadline
            )
            self._check_work(cancelled, deadline)
        result.processing.elapsed_ms = int((time.monotonic() - started) * 1000)
        return result

    def _check_work(self, cancelled: CancellationCheck | None, deadline: float | None) -> None:
        if cancelled and cancelled():
            from app.core.errors import JobCancelledError
            raise JobCancelledError("job was cancelled")
        if deadline is not None and time.monotonic() >= deadline:
            raise JobTimeoutError("job exceeded its configured processing time")

    def _process_image(
        self, job_id, input_path, media_type, filename, size, engine_id, language, created,
        cancelled, progress, deadline,
    ) -> OCRResult:
        self._check_work(cancelled, deadline)
        temp_dir = contained_path(self.settings.temp_dir, job_id)
        try:
            with Image.open(input_path) as image:
                width, height = image.size
                if width * height > self.settings.max_image_pixels:
                    raise ResourceLimitError("image exceeds configured pixel limit")
                temp_dir.mkdir(parents=True, exist_ok=True)
                temp_path = contained_path(temp_dir, "page.png")
                try:
                    image.load()
                    image.convert("RGB").save(temp_path, format="PNG")
                except Image.DecompressionBombError as exc:
                    raise ResourceLimitError("image exceeds configured pixel limit") from exc
            engine = self.registry.get(engine_id)
            language = self.registry.normalize_language(engine_id, language)
            self._check_work(cancelled, deadline)
            remaining = max(0.0, deadline - time.monotonic()) if deadline else None
            blocks = engine.recognize_image(
                str(temp_path),
                language,
                timeout_seconds=remaining,
                cancelled=cancelled,
            )
            self._check_work(cancelled, deadline)
            text_blocks = [TextBlock(**block) for block in blocks]
            if progress:
                progress(1, 1)
            return OCRResult(
                job_id=job_id,
                status=JobStatus.COMPLETED,
                source=SourceMetadata(
                    safe_filename=filename, media_type=media_type, size_bytes=size
                ),
                document=DocumentMetadata(
                    page_count=1, width=float(width), height=float(height)
                ),
                processing=ProcessingMetadata(
                    method="ocr", engine=engine_id, model=engine.model_version
                ),
                pages=[
                    PageResult(
                        page_number=1, width=float(width), height=float(height),
                        text="\n".join(block.text for block in text_blocks),
                        blocks=text_blocks, method="ocr",
                    )
                ],
                created_at=created,
                completed_at=datetime.now(UTC),
            )
        finally:
            remove_tree(self.settings.temp_dir, temp_dir)

    def _process_pdf(
        self, job_id, input_path, media_type, filename, size, engine_id, language, created,
        page_range, cancelled, progress, deadline,
    ) -> OCRResult:
        pdf = fitz.open(input_path)
        pages: list[PageResult] = []
        engine = None
        total_pages = pdf.page_count
        temp_dir = None
        try:
            if total_pages > self.settings.max_pages:
                raise ResourceLimitError("PDF exceeds configured page limit")
            selected_pages = parse_page_range(page_range, total_pages)
            temp_dir = contained_path(self.settings.temp_dir, job_id)
            temp_dir.mkdir(parents=True, exist_ok=True)
            for position, index in enumerate(selected_pages, start=1):
                self._check_work(cancelled, deadline)
                fitz_page = pdf[index]
                rect = fitz_page.rect
                native = fitz_page.get_text("text", sort=True)
                has_images = bool(fitz_page.get_images(full=True))
                is_blank = not native.strip() and not has_images and not fitz_page.get_drawings()
                if is_blank or has_usable_native_text(fitz_page, native):
                    blocks = [
                        TextBlock(text=line, confidence=None, order=order)
                        for order, line in enumerate(native.splitlines())
                        if line.strip()
                    ]
                    pages.append(PageResult(
                        page_number=index + 1,
                        width=float(rect.width),
                        height=float(rect.height),
                        text=native,
                        blocks=blocks,
                        method="native_text",
                    ))
                else:
                    pixel_width = math.ceil(rect.width * self.settings.render_dpi / 72)
                    pixel_height = math.ceil(rect.height * self.settings.render_dpi / 72)
                    if pixel_width * pixel_height > self.settings.max_image_pixels:
                        raise ResourceLimitError(
                            "PDF page exceeds configured pixel limit at the selected DPI"
                        )
                    matrix = fitz.Matrix(
                        self.settings.render_dpi / 72,
                        self.settings.render_dpi / 72,
                    )
                    pix = fitz_page.get_pixmap(matrix=matrix, alpha=False)
                    image_path = contained_path(temp_dir, f"page-{index + 1}.png")
                    pix.save(str(image_path))
                    del pix
                    if engine is None:
                        engine = self.registry.get(engine_id)
                        language = self.registry.normalize_language(engine_id, language)
                    self._check_work(cancelled, deadline)
                    remaining = max(0.0, deadline - time.monotonic()) if deadline else None
                    blocks = engine.recognize_image(
                        str(image_path),
                        language,
                        timeout_seconds=remaining,
                        cancelled=cancelled,
                    )
                    self._check_work(cancelled, deadline)
                    text_blocks = [TextBlock(**block) for block in blocks]
                    pages.append(PageResult(
                        page_number=index + 1,
                        width=float(rect.width),
                        height=float(rect.height),
                        text="\n".join(block.text for block in text_blocks),
                        blocks=text_blocks,
                        method="ocr",
                    ))
                if progress:
                    progress(position, len(selected_pages))
        finally:
            pdf.close()
            if temp_dir is not None:
                remove_tree(self.settings.temp_dir, temp_dir)

        methods = {page.method for page in pages}
        method = "mixed" if len(methods) > 1 else (
            pages[0].method if pages else "native_text"
        )
        return OCRResult(
            job_id=job_id,
            status=JobStatus.COMPLETED,
            source=SourceMetadata(
                safe_filename=filename, media_type=media_type, size_bytes=size
            ),
            document=DocumentMetadata(page_count=total_pages),
            processing=ProcessingMetadata(
                method=method,
                engine=engine_id if engine is not None else "native",
                model=engine.model_version if engine is not None else None,
                render_dpi=self.settings.render_dpi,
            ),
            pages=pages,
            created_at=created,
            completed_at=datetime.now(UTC),
        )

    def create_searchable_pdf(
        self,
        result: OCRResult,
        source_path: str,
        cancelled: CancellationCheck | None = None,
        deadline: float | None = None,
    ) -> Path:
        output_dir = Path(self.settings.result_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = contained_path(output_dir, f"{result.job_id}.searchable.pdf")
        if output_path.is_symlink():
            raise InvalidInputError("storage path is invalid")
        temp_output = contained_path(
            output_dir, f".{result.job_id}.{uuid.uuid4().hex}.tmp.pdf"
        )
        document = None
        try:
            if result.source.media_type == "application/pdf":
                document = fitz.open(source_path)
            else:
                document = fitz.open()
                page_result = result.pages[0]
                page = document.new_page(
                    width=max((page_result.width or 1) * 72 / 96, 1),
                    height=max((page_result.height or 1) * 72 / 96, 1),
                )
                page.insert_image(page.rect, filename=source_path)
            for page_result in result.pages:
                self._check_work(cancelled, deadline)
                if page_result.method != "ocr":
                    continue
                page_index = page_result.page_number - 1
                if page_index < 0 or page_index >= len(document):
                    continue
                page = document[page_index]
                scale = (
                    72 / self.settings.render_dpi
                    if result.source.media_type == "application/pdf"
                    else 72 / 96
                )
                for block in page_result.blocks:
                    if not block.bounding_box:
                        continue
                    box = block.bounding_box
                    rectangle = fitz.Rect(
                        box.x * scale,
                        box.y * scale,
                        (box.x + box.width) * scale,
                        (box.y + box.height) * scale,
                    ) & page.rect
                    if rectangle.is_empty or not block.text:
                        continue
                    fontsize = max(4, min(18, rectangle.height * 0.8))
                    page.insert_textbox(
                        rectangle,
                        block.text,
                        fontsize=fontsize,
                        render_mode=3,
                        overlay=True,
                    )
            document.save(temp_output, garbage=4, deflate=True)
            document.close()
            document = None
            temp_output.replace(output_path)
            return output_path
        finally:
            remove_file(self.settings.result_dir, temp_output)
            if document is not None:
                document.close()
