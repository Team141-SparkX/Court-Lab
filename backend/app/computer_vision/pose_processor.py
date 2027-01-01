from contextlib import contextmanager
from pathlib import Path

import mediapipe as mp

from app.computer_vision.video_processor import bgr_to_rgb, iter_frames

vision = mp.tasks.vision


class ModelUnavailable(Exception):
    """The configured pose model could not be loaded."""


def _detect(frames, landmarker):
    previous_ms = -1
    for index, timestamp, frame in frames:
        # VIDEO mode needs strictly increasing integer milliseconds.
        timestamp_ms = max(previous_ms + 1, round(timestamp))
        previous_ms = timestamp_ms
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=bgr_to_rgb(frame))
        result = landmarker.detect_for_video(image, timestamp_ms)
        landmarks = result.pose_landmarks[0] if result.pose_landmarks else []
        yield index, timestamp_ms, landmarks


def create_landmarker(model_path: Path):
    if not model_path.is_file():
        raise ModelUnavailable
    try:
        options = vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
        )
        return vision.PoseLandmarker.create_from_options(options)
    except Exception as error:
        raise ModelUnavailable from error


@contextmanager
def iter_poses(path: Path, model_path: Path, frame_step: int = 1):
    """Yield frame index, milliseconds and one normalized pose or an empty list."""
    with iter_frames(path, frame_step) as frames:
        with create_landmarker(model_path) as landmarker:
            yield _detect(frames, landmarker)
