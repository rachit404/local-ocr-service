import shutil

import pytesseract
from pytesseract import Output


class TesseractAdapter:
    engine_id = "tesseract"
    model_version = "system-tesseract"

    def is_available(self) -> bool:
        return shutil.which("tesseract") is not None

    def recognize_image(self, image_path: str, language: str = "eng") -> list[dict]:
        if not self.is_available():
            raise RuntimeError("Tesseract executable is unavailable")
        data = pytesseract.image_to_data(
            image_path,
            lang=language,
            output_type=Output.DICT,
            config="--psm 11",
        )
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
