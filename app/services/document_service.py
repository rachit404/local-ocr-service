from pathlib import Path

import fitz
from PIL import Image, UnidentifiedImageError

from app.core.errors import InvalidInputError, ResourceLimitError, UnsupportedMediaError

PDF_SIGNATURE = b"%PDF"
IMAGE_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"II*\x00": "image/tiff",
    b"MM\x00*": "image/tiff",
    b"BM": "image/bmp",
}


def parse_page_range(page_range: str | None, page_count: int) -> list[int]:
    if not page_range:
        return list(range(page_count))
    selected: set[int] = set()
    try:
        for item in page_range.split(","):
            part = item.strip()
            if not part:
                raise ValueError
            if "-" in part:
                start_text, end_text = part.split("-", 1)
                start, end = int(start_text), int(end_text)
                if start > end:
                    raise ValueError
                selected.update(range(start - 1, end))
            else:
                selected.add(int(part) - 1)
    except ValueError as exc:
        raise InvalidInputError("page range must use values such as 1,3-5") from exc
    if not selected or min(selected) < 0 or max(selected) >= page_count:
        raise InvalidInputError("page range is outside the document")
    return sorted(selected)


def media_type_for_bytes(data: bytes) -> str:
    if data.startswith(PDF_SIGNATURE):
        return "application/pdf"
    for signature, media_type in IMAGE_SIGNATURES.items():
        if data.startswith(signature):
            return media_type
    raise UnsupportedMediaError("file type is not supported")


def validate_filename_media_type(filename: str, media_type: str) -> None:
    suffix = Path(filename.replace("\\", "/").split("/")[-1]).suffix.lower()
    extensions = {
        "application/pdf": {".pdf"},
        "image/png": {".png"},
        "image/jpeg": {".jpg", ".jpeg"},
        "image/tiff": {".tif", ".tiff"},
        "image/bmp": {".bmp"},
    }
    if suffix not in extensions.get(media_type, set()):
        raise UnsupportedMediaError("file extension does not match document content")


def safe_filename(original: str, job_id: str) -> str:
    del job_id
    name = (original or "document").replace("\\", "/").split("/")[-1]
    name = "".join(
        character for character in name
        if character not in {'/', '\\', '\x00', '<', '>', ':', '"', '|', '?', '*'}
    )
    name = name.strip() or "document"
    suffix = Path(name).suffix.lower()
    if suffix not in {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}:
        suffix = ""
    stem = Path(name).stem[:180].strip() or "document"
    return f"{stem}{suffix}"


def open_uploaded_document(
    path: Path, settings, data: bytes, original_filename: str | None = None
) -> tuple[str, str]:
    media_type = media_type_for_bytes(data)
    if original_filename:
        validate_filename_media_type(original_filename, media_type)
    if len(data) > settings.max_upload_bytes:
        raise ResourceLimitError("upload exceeds configured size limit")
    if len(data) == 0:
        raise InvalidInputError("uploaded file is empty")
    resolved = path.resolve()
    if not resolved.is_relative_to(settings.upload_dir.resolve()):
        raise InvalidInputError("storage path is invalid")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as document:
        document.write(data)
    return media_type, str(path)


def validate_document(data: bytes, media_type: str, settings, page_range: str | None = None) -> None:
    if media_type == "application/pdf":
        try:
            with fitz.open(stream=data, filetype="pdf") as document:
                if document.is_encrypted:
                    raise InvalidInputError("encrypted PDFs are not supported")
                if document.page_count > settings.max_pages:
                    raise ResourceLimitError("PDF exceeds configured page limit")
                if document.page_count < 1:
                    raise InvalidInputError("PDF contains no pages")
                parse_page_range(page_range, document.page_count)
        except (fitz.FileDataError, RuntimeError) as exc:
            raise InvalidInputError("PDF document is invalid or unreadable") from exc
        return
    try:
        from io import BytesIO
        with Image.open(BytesIO(data)) as image:
            width, height = image.size
            if width * height > settings.max_image_pixels:
                raise ResourceLimitError("image exceeds configured pixel limit")
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise InvalidInputError("image document is invalid or unreadable") from exc
