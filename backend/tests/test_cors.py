import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

pytestmark = pytest.mark.usefixtures("clean_env")
FRONTEND = "https://court.example.org"
LOCAL = ["http://localhost:5173", "http://127.0.0.1:5173", "http://127.0.0.1:3000"]


@pytest.fixture
def client(clean_env):
    return TestClient(create_app(Settings()))


@pytest.mark.parametrize("origin", LOCAL)
def test_development_origins(client, origin):
    response = client.get("/health", headers={"Origin": origin})
    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers
    assert Settings().cors_origins.count(origin) == 1


def test_unknown_origin(client):
    response = client.get("/", headers={"Origin": "https://unknown.example.org"})
    assert "access-control-allow-origin" not in response.headers


def test_preflight(client):
    response = client.options("/health", headers={
        "Origin": LOCAL[0],
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Content-Type, Accept",
    })
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == LOCAL[0]
    assert set(response.headers["access-control-allow-methods"].split(", ")) == {
        "GET", "POST", "OPTIONS"
    }


def test_invalid_preflight(client):
    response = client.options("/", headers={
        "Origin": "https://unknown.example.org",
        "Access-Control-Request-Method": "GET",
    })
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("environment", ["development", "production"])
def test_configured_origin(environment):
    settings = Settings(app_env=environment, frontend_url=FRONTEND + "/")
    client = TestClient(create_app(settings))
    response = client.get("/", headers={"Origin": FRONTEND})
    assert response.headers["access-control-allow-origin"] == FRONTEND


@pytest.mark.parametrize("origin", LOCAL)
def test_production_excludes_development_origins(origin):
    client = TestClient(create_app(Settings(app_env="production", frontend_url=FRONTEND)))
    response = client.get("/", headers={"Origin": origin})
    assert "access-control-allow-origin" not in response.headers
