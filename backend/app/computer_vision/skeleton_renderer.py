from math import isfinite

import cv2
import numpy as np

from app.schemas.pose import Landmark, StoredPose

# OpenCV colours are BGR.
GREEN = (94, 197, 34)
WHITE = (255, 255, 255)
OUTLINE = (61, 128, 21)
CONTRAST = (17, 17, 17)
CONNECTIONS = (
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),
    (15, 17), (15, 19), (15, 21), (17, 19),
    (16, 18), (16, 20), (16, 22), (18, 20),
    (11, 23), (12, 24), (23, 24),
    (23, 25), (25, 27), (24, 26), (26, 28),
    (27, 29), (29, 31), (27, 31), (28, 30), (30, 32), (28, 32),
)
MAX_GAP_SECONDS = 0.2
Points = dict[int, tuple[float, float]]


def reliable_points(landmarks: list[Landmark], threshold: float) -> Points:
    """Require visibility. Presence is an additional check when supplied."""
    points = {}
    for point in landmarks:
        if not 11 <= point.landmark_id <= 32:
            continue
        if point.visibility is None or not threshold <= point.visibility <= 1:
            continue
        if point.presence is not None and not threshold <= point.presence <= 1:
            continue
        if all(isfinite(v) and 0 <= v <= 1 for v in (point.x, point.y)):
            points[point.landmark_id] = (point.x, point.y)
    return points


def match_frame(pose: StoredPose, index: int, threshold: float, interpolate: bool):
    """Match original indices. Only adjacent sampled detections may bridge a gap."""
    slot, remainder = divmod(index, pose.frame_step)
    if not 0 <= slot < len(pose.frames):
        return {}, "none"
    left = pose.frames[slot]
    a = reliable_points(left.landmarks, threshold)
    if not remainder:
        return a, "detected" if a else "none"
    if (not interpolate or not a or slot + 1 >= len(pose.frames)
            or pose.frame_step > MAX_GAP_SECONDS * pose.fps):
        return {}, "none"
    right = pose.frames[slot + 1]
    b = reliable_points(right.landmarks, threshold)
    t = remainder / pose.frame_step
    points = {}
    for key in a.keys() & b.keys():
        x, y = a[key]
        u, v = b[key]
        points[key] = (x + (u - x) * t, y + (v - y) * t)
    return points, "interpolated" if points else "none"


def pixel_position(x, y, width, height):
    return round(x * (width - 1)), round(y * (height - 1))


def render_skeleton(frame: np.ndarray, points: Points) -> np.ndarray:
    """Draw filtered normalized body points on a separate BGR image."""
    result = frame.copy()
    height, width = frame.shape[:2]
    scale = min(width, height) / 720
    line = max(1, round(3 * scale))
    border = max(1, round(scale))
    radius = max(2, round(5 * scale))
    pixels = {
        key: pixel_position(x, y, width, height)
        for key, (x, y) in points.items()
        if 11 <= key <= 32 and 0 <= x <= 1 and 0 <= y <= 1
    }
    for colour, thickness in ((CONTRAST, line + 2 * border), (GREEN, line)):
        for start, end in CONNECTIONS:
            if start in pixels and end in pixels:
                cv2.line(result, pixels[start], pixels[end], colour, thickness, cv2.LINE_AA)
    for centre in pixels.values():
        cv2.circle(result, centre, radius + border, CONTRAST, -1, cv2.LINE_AA)
        cv2.circle(result, centre, radius, OUTLINE, -1, cv2.LINE_AA)
        cv2.circle(result, centre, max(1, radius - 2 * border), WHITE, -1, cv2.LINE_AA)
    return result
