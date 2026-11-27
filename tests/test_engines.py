import pytest

from app.core.errors import EngineUnavailableError, JobCancelledError, JobTimeoutError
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


def test_rapidocr_worker_is_terminated_when_initialization_exceeds_deadline():
    from app.engines.rapidocr import RapidOCRAdapter

    adapter = RapidOCRAdapter()
    assert adapter.is_available()
    with pytest.raises(JobTimeoutError, match="configured processing time"):
        adapter.recognize_image(
            "unused.png", language="auto", timeout_seconds=0.01
        )
    assert adapter._process is None


def test_rapidocr_worker_is_terminated_when_cancelled():
    from app.engines.rapidocr import RapidOCRAdapter

    adapter = RapidOCRAdapter()
    assert adapter.is_available()
    with pytest.raises(JobCancelledError, match="cancelled"):
        adapter.recognize_image(
            "unused.png",
            language="auto",
            timeout_seconds=5,
            cancelled=lambda: True,
        )
    assert adapter._process is None


def test_rapidocr_rejects_unverified_external_model_files(tmp_path):
    from app.engines.rapidocr import RapidOCRAdapter

    for filename in RapidOCRAdapter._model_filenames.values():
        (tmp_path / filename).write_bytes(b"not a verified model")
    adapter = RapidOCRAdapter(tmp_path)
    assert adapter._model_paths() is not None
    assert not adapter.is_available()
