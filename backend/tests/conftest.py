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


@pytest.fixture
def measurement_case(tmp_path, clean_env):
    """Stored, synthetic 2D samples at 100 ms intervals and a non-decodable sentinel video."""
    from types import SimpleNamespace
    from uuid import uuid4

    from app.schemas.pose import NAMES, StoredPose
    from app.services.pose_service import make_frame

    settings = Settings(
        upload_dir=tmp_path / "uploads", pose_output_dir=tmp_path / "poses",
        measurement_output_dir=tmp_path / "measurements",
    )
    settings.upload_dir.mkdir()
    settings.pose_output_dir.mkdir()
    uid = uuid4()
    video = settings.upload_dir / f"{uid}.mp4"
    video.write_bytes(b"should never be decoded")
    pose = settings.pose_output_dir / f"{uid}.json"
    frames = []
    for i in range(4):
        points = [
            SimpleNamespace(x=0.1 + j / 50 + i / 100, y=0.2 + (j % 4) / 10, z=0, visibility=1)
            for j in range(len(NAMES))
        ]
        frames.append(make_frame(i * 3, i * 100, points if i != 2 else []))
    data = StoredPose(
        schema_version=1, video_id=uid, total_frames=12, duration_seconds=0.4,
        frame_step=3, sampling_mode="automatic", effective_fps=10, target_fps=10,
        frames_processed=4, frames_with_pose=3, frames_without_pose=1, detection_rate=0.75,
        width=1000, height=500, fps=30, model="synthetic", frames=frames,
    )
    pose.write_text(data.model_dump_json())
    return SimpleNamespace(
        uid=uid, settings=settings, pose=pose, video=video,
        result=settings.measurement_output_dir / f"{uid}.json",
        url=f"/api/v1/videos/{uid}/measurements",
    )
