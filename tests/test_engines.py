from app.core.errors import EngineUnavailableError
from app.engines.registry import EngineRegistry


def test_registry_reports_disabled_engine_unavailable():
    registry = EngineRegistry(("rapidocr",))
    try:
        registry.get("tesseract")
    except EngineUnavailableError as exc:
        assert exc.code == "engine_unavailable"
    else:
        raise AssertionError("disabled engine resolved")


def test_engine_capabilities_are_metadata_only():
    registry = EngineRegistry(("rapidocr", "tesseract"))
    capabilities = registry.capabilities()
    assert {item.engine_id for item in capabilities} == {"rapidocr", "tesseract"}
