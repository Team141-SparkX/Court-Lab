from io import BytesIO

import pytest

from app.computer_vision.pose_processor import ModelUnavailable
from app.core.config import BACKEND_DIR
from scripts import download_pose_model as downloader


def test_existing_model(tmp_path, monkeypatch):
    target = tmp_path / "existing.task"
    data = (BACKEND_DIR / "models/pose_landmarker_lite.task").read_bytes()
    target.write_bytes(data)
    monkeypatch.setattr(downloader, "urlopen", lambda *a, **kw: pytest.fail("download"))
    downloader.setup_model(target)
    assert target.read_bytes() == data


@pytest.mark.parametrize("interrupted", [True, False])
def test_failed_download(tmp_path, monkeypatch, interrupted):
    target = tmp_path / "broken.task"
    target.write_bytes(b"old")

    def download(url, timeout):
        assert timeout > 0
        if interrupted:
            raise OSError("offline")
        return BytesIO(b"invalid model")

    monkeypatch.setattr(downloader, "urlopen", download)
    with pytest.raises((OSError, ModelUnavailable)):
        downloader.setup_model(target)
    assert target.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [target]


def test_install_from_local_copy(tmp_path, monkeypatch):
    target = tmp_path / "models" / "new.task"
    data = (BACKEND_DIR / "models/pose_landmarker_lite.task").read_bytes()
    monkeypatch.setattr(downloader, "urlopen", lambda *a, **kw: BytesIO(data))
    downloader.setup_model(target)
    assert target.read_bytes() == data
    assert list(target.parent.iterdir()) == [target]
