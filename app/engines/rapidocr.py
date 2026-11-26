import threading
from pathlib import Path


class RapidOCRAdapter:
    engine_id = "rapidocr"
    model_version = "package-managed"

    def __init__(self) -> None:
        self._engine = None
        self._lock = threading.Lock()

    def is_available(self) -> bool:
        import importlib.util
        return importlib.util.find_spec("rapidocr_onnxruntime") is not None

    def recognize_image(self, image_path: str, language: str = "eng") -> list[dict]:
        del language
        if not self.is_available():
            raise RuntimeError("RapidOCR package is unavailable")
        with self._lock:
            if self._engine is None:
                from rapidocr_onnxruntime import RapidOCR
                self._engine = RapidOCR()
            result, _ = self._engine(str(Path(image_path)))
        blocks: list[dict] = []
        if not result:
            return blocks
        for order, item in enumerate(result):
            points, text, confidence = item
            xs = [float(point[0]) for point in points]
            ys = [float(point[1]) for point in points]
            blocks.append({
                "text": str(text),
                "bounding_box": {
                    "x": min(xs),
                    "y": min(ys),
                    "width": max(xs) - min(xs),
                    "height": max(ys) - min(ys),
                },
                "confidence": float(confidence),
                "order": order,
            })
        return blocks

    def cleanup(self) -> None:
        self._engine = None
