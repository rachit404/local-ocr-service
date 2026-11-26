import time
from datetime import UTC, datetime
from pathlib import Path

import fitz
from PIL import Image

from app.core.errors import ResourceLimitError
from app.domain.models import (
    DocumentMetadata,
    JobStatus,
    OCRResult,
    PageResult,
    ProcessingMetadata,
    SourceMetadata,
    TextBlock,
)


class OCRService:
    def __init__(self, settings, registry) -> None:
        self.settings = settings
        self.registry = registry

    def process(self, job_id: str, input_path: str, media_type: str,
                safe_filename: str, size_bytes: int, engine_id: str,
                language: str = "eng", output_format: str = "json",
                page_range: str | None = None) -> OCRResult:
        del page_range
        started = time.monotonic()
        created = datetime.now(UTC)
        if media_type == "application/pdf":
            engine = None
            result = self._process_pdf(job_id, input_path, media_type, safe_filename,
                                       size_bytes, engine_id, engine, language, created)
        else:
            engine = self.registry.get(engine_id)
            result = self._process_image(job_id, input_path, media_type, safe_filename,
                                         size_bytes, engine_id, engine, language, created)
        elapsed = int((time.monotonic() - started) * 1000)
        result.processing.elapsed_ms = elapsed
        if output_format == "searchable_pdf":
            self._create_searchable_pdf(result)
        return result

    def _process_image(self, job_id, input_path, media_type, filename, size,
                       engine_id, engine, language, created):
        with Image.open(input_path) as image:
            image.load()
            width, height = image.size
            if width * height > self.settings.max_image_pixels:
                raise ResourceLimitError("image exceeds configured pixel limit")
            temp_path = Path(self.settings.temp_dir) / f"{job_id}.png"
            temp_path.parent.mkdir(parents=True, exist_ok=True)
            image.convert("RGB").save(temp_path, format="PNG")
        blocks = engine.recognize_image(str(temp_path), language)
        text_blocks = [TextBlock(**block) for block in blocks]
        page = PageResult(
            page_number=1, width=float(width), height=float(height),
            text="\n".join(block.text for block in text_blocks),
            blocks=text_blocks, method="ocr",
        )
        return OCRResult(
            job_id=job_id, status=JobStatus.COMPLETED,
            source=SourceMetadata(safe_filename=filename, media_type=media_type, size_bytes=size),
            document=DocumentMetadata(page_count=1, width=float(width), height=float(height)),
            processing=ProcessingMetadata(method="ocr", engine=engine_id,
                                           model=engine.model_version,
                                           render_dpi=None),
            pages=[page], created_at=created, completed_at=datetime.now(UTC),
        )

    def _process_pdf(self, job_id, input_path, media_type, filename, size,
                     engine_id, engine, language, created):
        pdf = fitz.open(input_path)
        if pdf.page_count > self.settings.max_pages:
            pdf.close()
            raise ResourceLimitError("PDF exceeds configured page limit")
        pages: list[PageResult] = []
        warnings: list[str] = []
        render_dir = Path(self.settings.temp_dir) / job_id
        render_dir.mkdir(parents=True, exist_ok=True)
        try:
            for index, fitz_page in enumerate(pdf):
                rect = fitz_page.rect
                native = fitz_page.get_text("text").strip()
                if len(native) >= 20:
                    blocks = []
                    for order, line in enumerate(native.splitlines()):
                        if line.strip():
                            blocks.append(TextBlock(text=line, confidence=None, order=order))
                    pages.append(PageResult(
                        page_number=index + 1, width=float(rect.width),
                        height=float(rect.height), text=native,
                        blocks=blocks, method="native_text",
                    ))
                    continue
                matrix = fitz.Matrix(self.settings.render_dpi / 72, self.settings.render_dpi / 72)
                pix = fitz_page.get_pixmap(matrix=matrix, alpha=False)
                image_path = render_dir / f"page-{index + 1}.png"
                pix.save(str(image_path))
                pix = None
                if engine is None:
                    engine = self.registry.get(engine_id)
                blocks = engine.recognize_image(str(image_path), language)
                text_blocks = [TextBlock(**block) for block in blocks]
                pages.append(PageResult(
                    page_number=index + 1, width=float(rect.width),
                    height=float(rect.height), text="\n".join(block.text for block in text_blocks),
                    blocks=text_blocks, method="ocr",
                ))
        finally:
            pdf.close()
        method = "mixed" if len({page.method for page in pages}) > 1 else (
            pages[0].method if pages else "native_text"
        )
        model = engine.model_version if engine is not None else None
        return OCRResult(
            job_id=job_id, status=JobStatus.COMPLETED,
            source=SourceMetadata(safe_filename=filename, media_type=media_type, size_bytes=size),
            document=DocumentMetadata(page_count=len(pages)),
            processing=ProcessingMetadata(
                method=method,
                engine=engine_id if engine is not None else "native",
                model=model,
                render_dpi=self.settings.render_dpi,
            ),
            pages=pages, warnings=warnings, created_at=created,
            completed_at=datetime.now(UTC),
        )

    def _create_searchable_pdf(self, result: OCRResult) -> None:
        output_dir = Path(self.settings.result_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{result.job_id}.searchable.pdf"
        doc = fitz.open()
        for page_result in result.pages:
            width = page_result.width or 612
            height = page_result.height or 792
            page = doc.new_page(width=width, height=height)
            page.insert_text((72, 72), page_result.text[:10000], fontsize=8)
        doc.save(str(output_path))
        doc.close()
