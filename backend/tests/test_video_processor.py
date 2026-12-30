from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from app.computer_vision.video_processor import (
    InvalidVideo,
    bgr_to_rgb,
    extract_metadata,
    iter_frames,
)


@pytest.fixture
def clip(tmp_path, video_bytes):
    path = tmp_path / "clip.mp4"
    path.write_bytes(video_bytes)
    return path


def test_metadata(clip):
    result = extract_metadata(clip, 2)
    assert result["duration_seconds"] == pytest.approx(1.0)
    assert result["fps"] == pytest.approx(10)
    assert result["frame_count"] == 10
    assert result["file_size_bytes"] == clip.stat().st_size
    assert result["is_decodable"] is True
    clip.unlink()


@pytest.mark.parametrize("step", [1, 3, 12])
def test_frames(clip, step):
    indices = []
    with iter_frames(clip, step) as frames:
        for index, ms, frame in frames:
            indices.append(index)
            assert ms == pytest.approx(index * 100)
            assert isinstance(frame, np.ndarray)
            assert frame.shape == (48, 64, 3)
            assert frame[0, 0, 0] == pytest.approx(20 * index, abs=8)
            assert np.array_equal(bgr_to_rgb(frame), frame[:, :, ::-1])
    assert indices == list(range(0, 10, step))
    assert list(clip.parent.iterdir()) == [clip]
    clip.unlink()


@pytest.mark.parametrize("step", [0, -1, True, 1.5, "2", None])
def test_bad_step(step, tmp_path):
    with pytest.raises(ValueError, match="positive integer"):
        with iter_frames(tmp_path / "missing.mp4", step):
            pytest.fail("Invalid step was accepted")


def test_early_exit(clip):
    with iter_frames(clip) as frames:
        next(frames)
    clip.unlink()


def test_consumer_error(clip):
    with pytest.raises(RuntimeError):
        with iter_frames(clip) as frames:
            next(frames)
            raise RuntimeError("stop")
    clip.unlink()


@pytest.mark.parametrize("prop,value", [
    (cv2.CAP_PROP_FPS, 0),
    (cv2.CAP_PROP_FPS, -1),
    (cv2.CAP_PROP_FPS, float("inf")),
    (cv2.CAP_PROP_FPS, float("nan")),
    (cv2.CAP_PROP_FRAME_COUNT, 0),
    (cv2.CAP_PROP_FRAME_COUNT, -1),
    (cv2.CAP_PROP_FRAME_COUNT, 1.5),
    (cv2.CAP_PROP_FRAME_WIDTH, 0),
    (cv2.CAP_PROP_FRAME_HEIGHT, -1),
])
def test_invalid_properties(clip, monkeypatch, prop, value):
    real = cv2.VideoCapture()
    capture = Mock(wraps=real)
    get = real.get
    capture.get.side_effect = lambda key: value if key == prop else get(key)
    monkeypatch.setattr(cv2, "VideoCapture", lambda: capture)
    with pytest.raises(InvalidVideo, match="metadata"):
        extract_metadata(clip, 30)
    capture.release.assert_called_once()


def test_no_frames(clip, monkeypatch):
    capture = Mock(wraps=cv2.VideoCapture())
    capture.read.return_value = (False, None)
    monkeypatch.setattr(cv2, "VideoCapture", lambda: capture)
    with pytest.raises(InvalidVideo, match="no readable frames"):
        extract_metadata(clip, 30)
    capture.release.assert_called_once()
