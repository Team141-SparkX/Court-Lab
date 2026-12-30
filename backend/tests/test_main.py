from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_status():
    assert client.get("/").status_code == 200


def test_root_response():
    assert client.get("/").json() == {
        "message": "Welcome to CourtLab API",
        "version": "0.1.0",
        "docs": "/docs",
    }


def test_health_status():
    assert client.get("/health").status_code == 200


def test_health_response():
    assert client.get("/health").json() == {
        "status": "healthy",
        "service": "CourtLab API",
        "version": "0.1.0",
    }


def test_swagger_docs():
    response = client.get("/docs")
    assert response.status_code == 200
    assert "SwaggerUIBundle" in response.text


def test_redoc():
    response = client.get("/redoc")
    assert response.status_code == 200
    assert "<redoc" in response.text


def test_openapi_title():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "CourtLab API"


def test_unknown_endpoint():
    assert client.get("/unknown").status_code == 404
