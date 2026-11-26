from typing import Protocol


class EngineAdapter(Protocol):
    engine_id: str
    model_version: str | None

    def is_available(self) -> bool: ...
    def recognize_image(self, image_path: str, language: str = "eng") -> list[dict]: ...
    def cleanup(self) -> None: ...
