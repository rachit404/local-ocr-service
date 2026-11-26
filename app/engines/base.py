from dataclasses import dataclass


@dataclass(frozen=True)
class EngineCapability:
    engine_id: str
    model_version: str | None
    available: bool
    languages: tuple[str, ...]
    supports_bounding_boxes: bool
    supports_confidence: bool
    language_selection: bool
    language_mode: str
