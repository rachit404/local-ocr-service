from pathlib import Path

from app.core.errors import InvalidInputError, ResourceLimitError, UnsupportedMediaError

PDF_SIGNATURE = b"%PDF"
IMAGE_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"II*\x00": "image/tiff",
    b"MM\x00*": "image/tiff",
    b"BM": "image/bmp",
}


def media_type_for_bytes(data: bytes) -> str:
    if data.startswith(PDF_SIGNATURE):
        return "application/pdf"
    for signature, media_type in IMAGE_SIGNATURES.items():
        if data.startswith(signature):
            return media_type
    raise UnsupportedMediaError("file type is not supported")


def safe_filename(original: str, job_id: str) -> str:
    del job_id
    name = Path(original or "document").name
    name = "".join(character for character in name if character not in {'/', '\\', '\x00'})
    name = name.strip() or "document"
    suffix = Path(name).suffix.lower()
    if suffix not in {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}:
        suffix = ""
    stem = Path(name).stem[:180].strip() or "document"
    return f"{stem}{suffix}"


def open_uploaded_document(path: Path, settings, data: bytes) -> tuple[str, str]:
    media_type = media_type_for_bytes(data)
    if len(data) > settings.max_upload_bytes:
        raise ResourceLimitError("upload exceeds configured size limit")
    if len(data) == 0:
        raise InvalidInputError("uploaded file is empty")
    path.write_bytes(data)
    return media_type, str(path)
