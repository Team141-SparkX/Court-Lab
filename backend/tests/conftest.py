import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from app.core.config import Settings


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    if config.option.basetemp is not None:
        return

    # Give each run its own workspace so different Windows users never
    # have to remove each other's private pytest directories.
    root = Path(__file__).resolve().parents[1] / ".pytest-tmp"
    root.mkdir(exist_ok=True)
    run = TemporaryDirectory(dir=root)
    config.add_cleanup(run.cleanup)
    config.option.basetemp = str(Path(run.name) / "fixtures")


@pytest.fixture
def clean_env(monkeypatch):
    for key in list(os.environ):
        if key.lower() in Settings.model_fields:
            monkeypatch.delenv(key)
    monkeypatch.setitem(Settings.model_config, "env_file", None)


def generate_video(tmp_path, count):
    import cv2
    import numpy as np

    path = tmp_path / "fixture.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 48))
    try:
        assert writer.isOpened(), "OpenCV needs an available mp4v encoder"
        for index in range(count):
            writer.write(np.full((48, 64, 3), (20 * index, 80, 200), dtype=np.uint8))
    finally:
        writer.release()
    data = path.read_bytes()
    path.unlink()
    return data


@pytest.fixture
def video_bytes(tmp_path):
    return generate_video(tmp_path, 10)


@pytest.fixture
def long_video(tmp_path):
    return generate_video(tmp_path, 11)


@pytest.fixture
def limit_video(video_bytes):
    # Fill the remaining space with a valid MP4 free-space box.
    remaining = 1024 * 1024 - len(video_bytes)
    return video_bytes + remaining.to_bytes(4, "big") + b"free" + bytes(remaining - 8)
