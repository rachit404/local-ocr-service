from app.core.errors import EngineUnavailableError
from app.engines.base import EngineCapability
from app.engines.rapidocr import RapidOCRAdapter
from app.engines.tesseract import TesseractAdapter


class EngineRegistry:
    def __init__(self, enabled_ids: tuple[str, ...]) -> None:
        candidates = {
            "rapidocr": RapidOCRAdapter(),
            "tesseract": TesseractAdapter(),
        }
        self._engines = {engine_id: candidates[engine_id]
                         for engine_id in enabled_ids if engine_id in candidates}

    def get(self, engine_id: str):
        engine = self._engines.get(engine_id)
        if engine is None:
            raise EngineUnavailableError("requested engine is not enabled")
        if not engine.is_available():
            raise EngineUnavailableError("requested engine is unavailable")
        return engine

    def capabilities(self) -> list[EngineCapability]:
        return [
            EngineCapability(
                engine_id=engine.engine_id,
                model_version=engine.model_version,
                available=engine.is_available(),
                languages=("eng",),
                supports_bounding_boxes=True,
                supports_confidence=True,
            )
            for engine in self._engines.values()
        ]
