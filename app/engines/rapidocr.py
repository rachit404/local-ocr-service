import threading
from pathlib import Path
from typing import ClassVar


class RapidOCRAdapter:
    engine_id = "rapidocr"
    model_version = "PP-OCRv4 ONNX"
    languages = ("en", "ch")
    supports_bounding_boxes = True
    supports_confidence = True
    language_selection = False

    _model_filenames: ClassVar[dict[str, str]] = {
        "det_model_path": "ch_PP-OCRv4_det_infer.onnx",
        "rec_model_path": "ch_PP-OCRv4_rec_infer.onnx",
        "cls_model_path": "ch_ppocr_mobile_v2.0_cls_infer.onnx",
    }

    def __init__(self, model_dir: Path | None = None) -> None:
        self.model_dir = model_dir or Path("models")
        self._engine = None
        self._lock = threading.Lock()

    def _model_paths(self) -> dict[str, Path] | None:
        import importlib.util

        spec = importlib.util.find_spec("rapidocr_onnxruntime")
        if spec is None or spec.origin is None:
            return None
        external = {
            key: self.model_dir / filename
            for key, filename in self._model_filenames.items()
        }
        if all(path.is_file() for path in external.values()):
            return external
        package = Path(spec.origin).parent
        bundled = {
            key: package / "models" / filename
            for key, filename in self._model_filenames.items()
        }
        return bundled if all(path.is_file() for path in bundled.values()) else None

    def is_available(self) -> bool:
        return self._model_paths() is not None

    def recognize_image(
        self, image_path: str, language: str = "en", timeout_seconds: float | None = None
    ) -> list[dict]:
        del timeout_seconds
        if language != "auto":
            raise ValueError("RapidOCR uses automatic bilingual language recognition")
        model_paths = self._model_paths()
        if model_paths is None:
            raise RuntimeError("RapidOCR package is unavailable")
        with self._lock:
            if self._engine is None:
                from rapidocr_onnxruntime import RapidOCR

                self._engine = RapidOCR(
                    **{key: str(path) for key, path in model_paths.items()}
                )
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
