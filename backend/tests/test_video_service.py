from io import BytesIO
from uuid import uuid4

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from app.core.config import BACKEND_DIR, Settings
from app.services import video_service

# Synthetic file type box only, without decodable video.
HEADER = b"\x00\x00\x00\x14ftypisom\x00\x00\x00\x00isom"


def make_upload(data, name="shot.mp4"):
    return UploadFile(BytesIO(data), filename=name, headers=Headers({"content-type": "video/mp4"}))


def test_upload_directory(clean_env, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert Settings().upload_dir == BACKEND_DIR / "uploads"
    monkeypatch.setenv("UPLOAD_DIR", "uploads/test")
    assert Settings().upload_dir == BACKEND_DIR / "uploads/test"


@pytest.mark.parametrize("name", [None, "", " ", "..", "bad\x00.mp4"])
def test_invalid_name(clean_env, tmp_path, name):
    with pytest.raises(HTTPException) as error:
        video_service.save_video(make_upload(HEADER, name), Settings(upload_dir=tmp_path))
    assert error.value.status_code == 400
    assert not list(tmp_path.iterdir())


def test_existing_file_preserved(clean_env, tmp_path, monkeypatch):
    video_id = uuid4()
    path = tmp_path / f"{video_id}.mp4"
    path.write_bytes(b"existing")
    monkeypatch.setattr(video_service, "uuid4", lambda: video_id)
    with pytest.raises(FileExistsError):
        video_service.save_video(make_upload(HEADER), Settings(upload_dir=tmp_path))
    assert path.read_bytes() == b"existing"


def test_copy_failure(clean_env, tmp_path, monkeypatch):
    upload = make_upload(HEADER)
    chunks = iter([HEADER])

    def read(size):
        assert size == video_service.CHUNK_SIZE
        if chunk := next(chunks, None):
            return chunk
        raise OSError("interrupted read")

    monkeypatch.setattr(upload.file, "read", read)
    with pytest.raises(OSError):
        video_service.save_video(upload, Settings(upload_dir=tmp_path))
    assert not list(tmp_path.iterdir())


def test_size_boundary(clean_env, tmp_path):
    settings = Settings(upload_dir=tmp_path, max_video_size_mb=1)
    data = HEADER.ljust(1024 * 1024, b"x")
    result = video_service.save_video(make_upload(data), settings)
    path = tmp_path / f"{result.video_id}.mp4"
    assert path.read_bytes() == data
    assert result.file_size_bytes == len(data)
    with pytest.raises(HTTPException) as error:
        video_service.save_video(make_upload(data + b"x"), settings)
    assert error.value.status_code == 413
    assert list(tmp_path.iterdir()) == [path]
