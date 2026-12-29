from contextlib import contextmanager
from math import isfinite
from pathlib import Path

import cv2
import numpy as np


class InvalidVideo(ValueError):
    """The input cannot be decoded or has unusable metadata."""


@contextmanager
def open_video(path: Path):
    capture = cv2.VideoCapture()
    try:
        if not capture.open(str(path)):
            raise InvalidVideo("Video cannot be decoded.")
        yield capture
    finally:
        capture.release()


def positive(value: float, label: str, *, integer=False):
    if not isfinite(value) or value <= 0 or (integer and not float(value).is_integer()):
        raise InvalidVideo(f"Invalid video metadata ({label}).")
    return int(value) if integer else value


def extract_metadata(path: Path, max_duration_seconds: int) -> dict:
    """Estimate duration from stream properties and verify the first frame."""
    size = path.stat().st_size
    with open_video(path) as capture:
        ok, frame = capture.read()
        if not ok or frame is None or not frame.size:
            raise InvalidVideo("Video contains no readable frames.")
        width = positive(capture.get(cv2.CAP_PROP_FRAME_WIDTH), "width", integer=True)
        height = positive(capture.get(cv2.CAP_PROP_FRAME_HEIGHT), "height", integer=True)
        fps = positive(capture.get(cv2.CAP_PROP_FPS), "FPS")
        count = positive(capture.get(cv2.CAP_PROP_FRAME_COUNT), "frame count", integer=True)
        duration = positive(count / fps, "duration")
        if duration > max_duration_seconds:
            raise InvalidVideo(f"Video exceeds the {max_duration_seconds} second limit.")
        return {
            "width": width,
            "height": height,
            "fps": fps,
            "frame_count": count,
            "duration_seconds": duration,
            "file_size_bytes": size,
            "is_decodable": True,
        }


def _frames(capture, fps, step):
    index = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            return
        if index % step == 0:
            yield index, index * 1000 / fps, frame
        index += 1


@contextmanager
def iter_frames(path: Path, frame_step: int = 1):
    """Use with iter_frames(path) as frames to release even after a break.

    Yield zero-based index, estimated milliseconds and a BGR NumPy array.
    Average FPS cannot represent variable frame intervals exactly.
    """
    if type(frame_step) is not int or frame_step < 1:
        raise ValueError("Frame step must be a positive integer.")
    with open_video(path) as capture:
        fps = positive(capture.get(cv2.CAP_PROP_FPS), "FPS")
        yield _frames(capture, fps, frame_step)


def bgr_to_rgb(frame: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
