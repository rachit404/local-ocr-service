import shutil
from collections.abc import Callable

import pytesseract
from pytesseract import Output

from app.core.errors import EngineUnavailableError, JobCancelledError, JobTimeoutError


class TesseractAdapter:
    engine_id = "tesseract"
    supports_bounding_boxes = True
    supports_confidence = True
    language_selection = True

    @property
    def model_version(self) -> str:
        if not self.is_available():
            return "Tesseract (not available)"
        try:
            return f"Tesseract {pytesseract.get_tesseract_version()}"
        except (pytesseract.TesseractNotFoundError, pytesseract.TesseractError):
            return "Tesseract (version unavailable)"

    def languages(self) -> tuple[str, ...]:
        if not self.is_available():
            return ()
        try:
            return tuple(
                language
                for language in sorted(pytesseract.get_languages(config=""))
                if language != "osd"
            )
        except (pytesseract.TesseractNotFoundError, pytesseract.TesseractError):
            return ()

    def is_available(self) -> bool:
        return shutil.which("tesseract") is not None

    def recognize_image(
        self,
        image_path: str,
        language: str = "eng",
        timeout_seconds: float | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> list[dict]:
        if cancelled and cancelled():
            raise JobCancelledError("job was cancelled")
        if not self.is_available():
            raise EngineUnavailableError("Tesseract executable or language data is unavailable")
        supported = self.languages()
        if language not in supported:
            raise ValueError("requested language is unavailable in Tesseract")
        try:
            data = pytesseract.image_to_data(
                image_path,
                lang=language,
                output_type=Output.DICT,
                config="--psm 11",
                timeout=max(0.001, timeout_seconds) if timeout_seconds is not None else None,
            )
        except RuntimeError as exc:
            if "timeout" in str(exc).lower():
                raise JobTimeoutError("job exceeded its configured processing time") from exc
            raise
        if cancelled and cancelled():
            raise JobCancelledError("job was cancelled")
        blocks: list[dict] = []
        order = 0
        for text, confidence, left, top, width, height in zip(
            data["text"], data["conf"], data["left"], data["top"], data["width"], data["height"]
        ):
            if not text.strip():
                continue
            value = float(confidence)
            blocks.append({
                "text": text,
                "bounding_box": {
                    "x": float(left),
                    "y": float(top),
                    "width": float(width),
                    "height": float(height),
                },
                "confidence": None if value < 0 else value / 100.0,
                "order": order,
            })
            order += 1
        return blocks

    def cleanup(self) -> None:
        return None
