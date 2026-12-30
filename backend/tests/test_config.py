from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import ROOT_ENV, Settings
from app.main import create_app

pytestmark = pytest.mark.usefixtures("clean_env")


def test_defaults():
    assert Settings().model_dump() == {
        "app_name": "CourtLab API",
        "app_env": "development",
        "debug": False,
        "database_url": "sqlite:///./data/courtlab.db",
        "frontend_url": "http://localhost:5173",
        "max_video_size_mb": 50,
        "max_video_duration_seconds": 30,
    }


def test_start_without_env_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert ROOT_ENV == Path(__file__).resolve().parents[2] / ".env"
    with TestClient(create_app(Settings(_env_file=tmp_path / "missing.env"))) as client:
        assert client.get("/health").status_code == 200


def test_environment_overrides_defaults(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("APP_NAME", "Test API")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("MAX_VIDEO_SIZE_MB", "75")
    settings = Settings()
    assert settings.app_env == "testing"
    assert settings.max_video_size_mb == 75
    app = create_app(settings)
    assert app.debug is True
    client = TestClient(app)
    assert client.get("/health").json()["service"] == "Test API"
    assert client.get("/").json()["message"] == "Welcome to Test API"


def test_environment_overrides_file(tmp_path, monkeypatch):
    file = tmp_path / "test.env"
    file.write_text("APP_NAME=Café\nDEBUG=false\nUNRELATED=ok\n", encoding="utf-8")
    monkeypatch.setenv("DEBUG", "true")
    settings = Settings(_env_file=file)
    assert settings.app_name == "Café"
    assert settings.debug is True


def test_empty_values(tmp_path, monkeypatch):
    defaults = Settings()
    file = tmp_path / "empty.env"
    file.write_text("".join(f"{key.upper()}=\n" for key in Settings.model_fields), encoding="utf-8")
    assert Settings(_env_file=file) == defaults
    for key in Settings.model_fields:
        monkeypatch.setenv(key.upper(), "")
    assert Settings() == defaults


@pytest.mark.parametrize("field,value", [
    ("APP_ENV", "staging"),
    ("MAX_VIDEO_SIZE_MB", "-1"),
    ("MAX_VIDEO_SIZE_MB", "0"),
    ("MAX_VIDEO_DURATION_SECONDS", "-1"),
    ("MAX_VIDEO_DURATION_SECONDS", "0"),
])
def test_invalid_environment(field, value, monkeypatch):
    monkeypatch.setenv(field, value)
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize("url", [
    "*", "https://*.example.org", "invalid", "ftp://example.org",
    "http://", "https://user:pass@example.org", "https://example.org/path",
    "https://example.org/../", "https://example.org?q=1", "https://example.org#part",
    "http://localhost:99999",
])
def test_invalid_origin(url):
    with pytest.raises(ValidationError):
        Settings(frontend_url=url)


@pytest.mark.parametrize("origin", [
    "*", "http://localhost:5173", "https://localhost", "http://127.0.0.1:5173",
    "http://[::1]:5173", "http://0.0.0.0",
])
def test_production_rejects_local_or_wildcard(origin):
    with pytest.raises(ValidationError):
        Settings(app_env="production", frontend_url=origin)


def test_production_requires_explicit_origin():
    with pytest.raises(ValidationError):
        Settings(app_env="production")
