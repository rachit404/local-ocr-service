from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_settings_defaults_are_local(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        upload_dir=tmp_path / "uploads",
        temp_dir=tmp_path / "temp",
        result_dir=tmp_path / "results",
        model_dir=tmp_path / "models",
        database_path=tmp_path / "jobs.sqlite3",
    )
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000
    assert settings.worker_count == 1


def test_health_endpoint(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        upload_dir=tmp_path / "uploads",
        temp_dir=tmp_path / "temp",
        result_dir=tmp_path / "results",
        model_dir=tmp_path / "models",
        database_path=tmp_path / "jobs.sqlite3",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_database_is_created(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        upload_dir=tmp_path / "uploads",
        temp_dir=tmp_path / "temp",
        result_dir=tmp_path / "results",
        model_dir=tmp_path / "models",
        database_path=tmp_path / "jobs.sqlite3",
    )
    create_app(settings)
    assert tmp_path.joinpath("jobs.sqlite3").is_file()


def test_engines_and_batch_routes(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        upload_dir=tmp_path / "uploads",
        temp_dir=tmp_path / "temp",
        result_dir=tmp_path / "results",
        model_dir=tmp_path / "models",
        database_path=tmp_path / "jobs.sqlite3",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        engines = client.get("/v1/engines")
    assert engines.status_code == 200
    assert "engines" in engines.json()
