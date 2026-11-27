import hashlib
import multiprocessing
import threading
import time
from pathlib import Path
from typing import ClassVar

from app.core.errors import JobCancelledError, JobTimeoutError


def _rapidocr_worker(connection, model_paths: dict[str, str]) -> None:
    try:
        from rapidocr_onnxruntime import RapidOCR

        engine = RapidOCR(**model_paths)
        connection.send(("ready", None))
        while True:
            image_path = connection.recv()
            if image_path is None:
                return
            result, _ = engine(image_path)
            blocks: list[dict] = []
            for order, item in enumerate(result or []):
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
            connection.send(("result", blocks))
    except EOFError:
        return
    except Exception as exc:  # noqa: BLE001 - only the exception type crosses process boundary
        try:
            connection.send(("error", exc.__class__.__name__))
        except (BrokenPipeError, OSError):
            pass
    finally:
        connection.close()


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
    _model_hashes: ClassVar[dict[str, str]] = {
        "ch_PP-OCRv4_det_infer.onnx":
            "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9",
        "ch_PP-OCRv4_rec_infer.onnx":
            "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b",
        "ch_ppocr_mobile_v2.0_cls_infer.onnx":
            "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
    }

    def __init__(self, model_dir: Path | None = None) -> None:
        self.model_dir = model_dir or Path("models")
        self._process = None
        self._connection = None
        self._lock = threading.Lock()
        self._verification_signature: tuple[tuple[str, int, int], ...] | None = None
        self._models_verified = False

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
        paths = self._model_paths()
        return paths is not None and self._verify_model_paths(paths)

    def _verify_model_paths(self, paths: dict[str, Path]) -> bool:
        signature = tuple(
            (str(path.resolve()), path.stat().st_size, path.stat().st_mtime_ns)
            for path in paths.values()
        )
        if signature == self._verification_signature:
            return self._models_verified

        self._models_verified = all(
            self._sha256(path) == self._model_hashes[path.name]
            for path in paths.values()
        )
        self._verification_signature = signature
        return self._models_verified

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as model:
            for chunk in iter(lambda: model.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def recognize_image(
        self,
        image_path: str,
        language: str = "en",
        timeout_seconds: float | None = None,
        cancelled=None,
    ) -> list[dict]:
        if language != "auto":
            raise ValueError("RapidOCR uses automatic bilingual language recognition")
        model_paths = self._model_paths()
        if model_paths is None or not self._verify_model_paths(model_paths):
            raise RuntimeError("RapidOCR model files are unavailable or failed verification")
        timeout = timeout_seconds if timeout_seconds is not None else 300.0
        deadline = time.monotonic() + timeout
        with self._lock:
            self._ensure_worker(model_paths, deadline, cancelled)
            connection = self._connection
            if connection is None:
                raise RuntimeError("RapidOCR worker is unavailable")
            try:
                connection.send(str(Path(image_path)))
                message_type, payload = self._wait_for_message(deadline, cancelled)
            except (BrokenPipeError, EOFError, OSError) as exc:
                self._stop_worker(force=True)
                raise RuntimeError("RapidOCR worker stopped unexpectedly") from exc
            if message_type == "error":
                self._stop_worker(force=True)
                raise RuntimeError(f"RapidOCR worker failed: {payload}")
            if message_type != "result":
                self._stop_worker(force=True)
                raise RuntimeError("RapidOCR worker returned an invalid response")
            return payload

    def _ensure_worker(self, model_paths, deadline: float, cancelled) -> None:
        if self._process is not None and self._process.is_alive():
            return
        self._stop_worker(force=True)
        context = multiprocessing.get_context("spawn")
        parent, child = context.Pipe()
        process = context.Process(
            target=_rapidocr_worker,
            args=(child, {key: str(path) for key, path in model_paths.items()}),
            name="rapidocr-inference",
            daemon=True,
        )
        try:
            process.start()
        except (OSError, RuntimeError):
            parent.close()
            child.close()
            raise
        child.close()
        self._process = process
        self._connection = parent
        message_type, _ = self._wait_for_message(deadline, cancelled)
        if message_type != "ready":
            self._stop_worker(force=True)
            raise RuntimeError("RapidOCR worker could not initialize")

    def _wait_for_message(self, deadline: float, cancelled):
        connection = self._connection
        if connection is None:
            raise RuntimeError("RapidOCR worker is unavailable")
        while True:
            if cancelled is not None and cancelled():
                self._stop_worker(force=True)
                raise JobCancelledError("job was cancelled")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._stop_worker(force=True)
                raise JobTimeoutError("job exceeded its configured processing time")
            if connection.poll(min(remaining, 0.05)):
                try:
                    return connection.recv()
                except EOFError as exc:
                    self._stop_worker(force=True)
                    raise RuntimeError("RapidOCR worker stopped unexpectedly") from exc
            if self._process is None or not self._process.is_alive():
                self._stop_worker(force=True)
                raise RuntimeError("RapidOCR worker stopped unexpectedly")

    def _stop_worker(self, force: bool) -> None:
        process = self._process
        connection = self._connection
        self._process = None
        self._connection = None
        if connection is not None:
            if not force:
                try:
                    connection.send(None)
                except (BrokenPipeError, OSError):
                    pass
            connection.close()
        if process is not None:
            if process.is_alive() and force:
                process.terminate()
            process.join(timeout=1)
            if process.is_alive():
                process.kill()
                process.join()
            process.close()

    def cleanup(self) -> None:
        with self._lock:
            self._stop_worker(force=False)
