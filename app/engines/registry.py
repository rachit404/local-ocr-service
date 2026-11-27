from pathlib import Path

from app.core.errors import EngineUnavailableError
from app.engines.base import EngineCapability
from app.engines.rapidocr import RapidOCRAdapter
from app.engines.tesseract import TesseractAdapter


class EngineRegistry:
    def __init__(self, enabled_ids: tuple[str, ...], model_dir: Path | None = None) -> None:
        candidates = {
            "rapidocr": RapidOCRAdapter(model_dir),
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

    def normalize_language(self, engine_id: str, language: str) -> str:
        engine = self.get(engine_id)
        if engine_id == "rapidocr":
            if language not in {"auto", "en", "eng", "ch", "chi_sim", "chi_tra"}:
                from app.core.errors import InvalidInputError
                raise InvalidInputError("language is not supported by the selected OCR engine")
            return "auto"
        supported = engine.languages()
        if language not in supported:
            from app.core.errors import InvalidInputError
            raise InvalidInputError("language is not installed for the selected OCR engine")
        return language

    def capabilities(self) -> list[EngineCapability]:
        capabilities = []
        for engine in self._engines.values():
            if engine.engine_id == "rapidocr":
                languages = engine.languages
                language_mode = "Automatic bilingual English and Chinese recognition; not selectable."
            else:
                languages = engine.languages()
                language_mode = "Select one installed Tesseract language."
            available = engine.is_available() and (
                engine.engine_id != "tesseract" or bool(languages)
            )
            capabilities.append(
                EngineCapability(
                    engine_id=engine.engine_id,
                    model_version=engine.model_version,
                    available=available,
                    languages=languages,
                    supports_bounding_boxes=engine.supports_bounding_boxes,
                    supports_confidence=engine.supports_confidence,
                    language_selection=engine.language_selection,
                    language_mode=language_mode,
                )
            )
        return capabilities

    def cleanup(self) -> None:
        for engine in self._engines.values():
            engine.cleanup()
