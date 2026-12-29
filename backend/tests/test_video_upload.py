from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

URL = "/api/v1/videos/upload"
# Synthetic MP4 signature for upload validation only.
DATA = b"\x00\x00\x00\x14ftypisom\x00\x00\x00\x00isom"


@pytest.fixture
def client(clean_env, tmp_path):
    settings = Settings(upload_dir=tmp_path / "videos", max_video_size_mb=1)
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def upload(client, name="forehand.mp4", data=DATA, mime="video/mp4"):
    return client.post(URL, files={"file": (name, data, mime)})


@pytest.mark.parametrize("name", ["forehand.mp4", "forehand.MP4", "../forehand.mp4",
                                  r"..\private\forehand.mp4"])
def test_upload(client, tmp_path, name):
    response = upload(client, name)
    assert response.status_code == 201
    body = response.json()
    video_id = UUID(body["video_id"])
    assert video_id.version == 4
    assert body == {
        "video_id": str(video_id),
        "original_filename": "forehand.MP4" if name.endswith(".MP4") else "forehand.mp4",
        "file_size_bytes": len(DATA),
        "content_type": "video/mp4",
        "status": "uploaded",
        "message": "Video uploaded successfully",
    }
    assert (tmp_path / "videos" / f"{video_id}.mp4").read_bytes() == DATA


@pytest.mark.parametrize(
    "name,data,mime,status",
    [
        ("shot.mov", DATA, "video/mp4", 415),
        ("shot.mp4", DATA, "text/plain", 415),
        ("shot.mp4", b"", "video/mp4", 400),
        ("shot.mp4", b"ftyp in wrong position", "video/mp4", 400),
        ("   ", DATA, "video/mp4", 400),
        ("shot.mp4", DATA.ljust(1024 * 1024 + 1, b"x"), "video/mp4", 413),
    ],
    ids=["extension", "mime", "empty", "signature", "blank-name", "oversize"],
)
def test_rejected(client, tmp_path, name, data, mime, status):
    response = upload(client, name, data, mime)
    assert response.status_code == status
    assert response.json()["detail"]
    assert not list((tmp_path / "videos").glob("*"))


def test_missing_file(client):
    assert client.post(URL).status_code == 422


def test_exact_limit(client):
    response = upload(client, data=DATA.ljust(1024 * 1024, b"x"))
    assert response.status_code == 201
    assert response.json()["file_size_bytes"] == 1024 * 1024


def test_duplicate_names(client, tmp_path):
    ids = {upload(client).json()["video_id"] for _ in range(2)}
    assert len(ids) == 2
    assert {p.stem for p in (tmp_path / "videos").iterdir()} == ids


def test_storage_error(client, tmp_path):
    (tmp_path / "videos").touch()
    response = upload(client)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to store the video."}


def test_documentation(client):
    assert client.get("/docs").status_code == 200
    operation = client.get("/openapi.json").json()["paths"][URL]["post"]
    assert operation["tags"] == ["Videos"]
    assert "multipart/form-data" in operation["requestBody"]["content"]
    assert "201" in operation["responses"]


def test_upload_cors(client):
    origin = "http://localhost:5173"
    response = client.options(
        URL, headers={"Origin": origin, "Access-Control-Request-Method": "POST"}
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
