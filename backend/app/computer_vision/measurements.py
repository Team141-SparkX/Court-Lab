"""Approximate 2D image-plane measurements. Coordinates increase right and down."""
from collections import Counter
from math import acos, atan2, degrees, dist, isfinite, radians, sin
from statistics import fmean, median

import numpy as np

from app.schemas.measurement import (
    FrameQuality, MeasurementFrame, MeasurementSource, MeasurementSummary,
    MetricStats, ReliabilitySettings, SourceFrame,
)
from app.schemas.pose import NAMES

JOINTS = {
    "left_elbow_angle": (11, 13, 15),
    "right_elbow_angle": (12, 14, 16),
    "left_knee_angle": (23, 25, 27),
    "right_knee_angle": (24, 26, 28),
}
WRISTS = {"left": 15, "right": 16}
TILTS = {"shoulder_tilt": (11, 12), "hip_tilt": (23, 24)}
TORSO = (11, 12, 23, 24)
REQUIRED = sorted({i for triple in JOINTS.values() for i in triple})
UNITS = {
    **dict.fromkeys(JOINTS, "degrees"),
    "left_knee_flexion": "degrees",
    "right_knee_flexion": "degrees",
    **dict.fromkeys(TILTS, "degrees"),
    "torso_inclination": "degrees",
    "stance_width_pixels": "px",
    "stance_width_normalised": "torso lengths",
}
for side in WRISTS:
    UNITS.update({
        f"{side}_wrist_x": "px",
        f"{side}_wrist_y": "px",
        f"{side}_wrist_displacement": "px",
        f"{side}_wrist_speed_px_s": "px/s",
    })


def pixel_coordinates(x, y, width, height):
    return x * width, y * height


def joint_angle(a, b, c):
    """Internal angle ABC in degrees. None means unavailable, including zero-length arms."""
    if a is None or b is None or c is None:
        return None
    try:
        points = np.asarray([a, b, c], dtype=float)
    except (TypeError, ValueError, OverflowError):
        return None
    if points.shape != (3, 2) or not np.isfinite(points).all():
        return None
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        ba = points[0] - points[1]
        bc = points[2] - points[1]
        denominator = np.linalg.norm(ba) * np.linalg.norm(bc)
        if not isfinite(denominator) or denominator == 0:
            return None
        cosine = np.dot(ba, bc) / denominator
    return degrees(acos(np.clip(cosine, -1, 1))) if isfinite(cosine) else None


def line_tilt(a, b):
    """Positive rises toward screen right. Undirected orientation in [-90, 90)."""
    if a == b:
        return None
    return (degrees(atan2(a[1] - b[1], b[0] - a[0])) + 90) % 180 - 90


def midpoint(a, b):
    return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2


def crossed_torso(left_shoulder, right_shoulder, left_hip, right_hip):
    """Proper intersection of shoulder-to-hip segments is a warning, not proof of error."""
    def orientation(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    a, b, c, d = left_shoulder, left_hip, right_shoulder, right_hip
    return (orientation(a, b, c) * orientation(a, b, d) < 0
            and orientation(c, d, a) * orientation(c, d, b) < 0)


def point_issue(point, threshold):
    if point is None or point.x is None or point.y is None:
        return "missing_landmark"
    if not isfinite(point.x) or not isfinite(point.y):
        return "invalid_geometry"
    if not (0 <= point.x <= 1 and 0 <= point.y <= 1):
        return "outside_frame"
    if point.visibility is None or not threshold <= point.visibility <= 1:
        return "low_visibility"
    if point.presence is not None and not threshold <= point.presence <= 1:
        return "low_presence"
    return None


def separation_issue(length, minimum):
    if not isfinite(length) or length <= 0:
        return "invalid_geometry"
    if length < minimum:
        return "insufficient_separation"
    return None


def wrist_motion(previous, current, elapsed_ms, max_gap_ms):
    if elapsed_ms <= 0:
        return None, None, "invalid_timestamp"
    if elapsed_ms > max_gap_ms:
        return None, None, "time_gap"
    displacement = dist(previous, current)
    return displacement, displacement * 1000 / elapsed_ms, None


def measure_frame(frame: SourceFrame, width: int, height: int, rules: ReliabilitySettings,
                  previous: MeasurementFrame | None = None) -> MeasurementFrame:
    points, issues = {}, {}
    by_id = {p.landmark_id: p for p in frame.landmarks}
    for key in REQUIRED:
        point = by_id.get(key)
        issue = point_issue(point, rules.min_visibility) if frame.pose_detected else "missing_pose"
        if issue:
            issues[key] = issue
        else:
            points[key] = pixel_coordinates(point.x, point.y, width, height)

    values = {}
    unavailable = {}
    warnings = set()
    minimum = rules.min_separation_pixels

    def record(name, value, reason=None):
        if reason or value is None or not isfinite(value):
            unavailable[name] = reason or "invalid_geometry"
            values[name] = None
        else:
            values[name] = value

    def missing(*keys):
        return next((issues[i] for i in keys if i in issues), None)

    for name, ids in JOINTS.items():
        problem = missing(*ids)
        angle = None
        if not problem:
            a, b, c = (points[i] for i in ids)
            shorter = min(dist(a, b), dist(b, c))
            problem = separation_issue(shorter, minimum)
            if not problem:
                angle = joint_angle(a, b, c)
                # A folded projection is ambiguous even if both segments are long.
                if angle is not None and angle < 90 and shorter * sin(radians(angle)) < minimum:
                    warnings.add(name.removesuffix("_angle") + "_projection_overlap")
        record(name, angle, problem)
        if "knee" in name:
            flexion = 180 - angle if angle is not None else None
            record(name.replace("angle", "flexion"), flexion, problem)

    for name, ids in TILTS.items():
        problem = missing(*ids)
        tilt = None
        if not problem:
            a, b = (points[i] for i in ids)
            problem = separation_issue(dist(a, b), minimum)
            if not problem:
                tilt = line_tilt(a, b)
        record(name, tilt, problem)

    torso_issue = missing(*TORSO)
    inclination = None
    if not torso_issue:
        ls, rs, lh, rh = (points[i] for i in TORSO)
        shoulders, hips = midpoint(ls, rs), midpoint(lh, rh)
        length = dist(shoulders, hips)
        torso_issue = separation_issue(length, minimum)
        if crossed_torso(ls, rs, lh, rh):
            warnings.add("crossed_torso")
        if min(dist(ls, rs), dist(lh, rh)) < 0.15 * length:
            warnings.add("narrow_torso_projection")
        if not torso_issue:
            # From upward vertical, positive toward screen right.
            inclination = degrees(atan2(shoulders[0] - hips[0], hips[1] - shoulders[1]))
            if shoulders[1] >= hips[1]:
                warnings.add("unusual_torso_orientation")
    record("torso_inclination", inclination, torso_issue)

    stance_issue = missing(27, 28)
    stance = None
    if not stance_issue:
        stance = dist(points[27], points[28])
        stance_issue = separation_issue(stance, minimum)
    record("stance_width_pixels", stance, stance_issue)
    ratio = None if stance_issue or torso_issue else stance / length
    record("stance_width_normalised", ratio, stance_issue or torso_issue)

    for side, key in WRISTS.items():
        prefix = f"{side}_wrist_"
        problem = issues.get(key)
        x, y = points.get(key, (None, None))
        record(prefix + "x", x, problem)
        record(prefix + "y", y, problem)
        displacement = speed = None
        if not problem:
            if previous is None:
                problem = "first_frame"
            elif previous.measurements[prefix + "x"] is None:
                problem = "previous_wrist_unavailable"
            else:
                prior = previous.measurements[prefix + "x"], previous.measurements[prefix + "y"]
                displacement, speed, problem = wrist_motion(
                    prior, (x, y), frame.timestamp_ms - previous.timestamp_ms, rules.max_wrist_gap_ms
                )
        record(prefix + "displacement", displacement, problem)
        record(prefix + "speed_px_s", speed, problem)

    warnings.update(unavailable.values())
    warnings.update(issues.values())
    return MeasurementFrame(
        frame_index=frame.frame_index, timestamp_ms=frame.timestamp_ms,
        pose_detected=frame.pose_detected, measurements=values,
        quality=FrameQuality(
            available_metrics=len(values) - len(unavailable),
            unavailable_metrics=unavailable,
            landmark_issues={NAMES[i]: reason for i, reason in issues.items()},
            warnings=sorted(warnings),
        ),
    )


def metric_stats(frames, name):
    pairs = [(f.frame_index, f.measurements[name]) for f in frames if f.measurements[name] is not None]
    counts = dict(valid_frames=len(pairs), unavailable_frames=len(frames) - len(pairs),
                  coverage_percent=100 * len(pairs) / len(frames) if frames else 0)
    if not pairs:
        return MetricStats(**counts)
    low = min(pairs, key=lambda pair: pair[1])
    high = max(pairs, key=lambda pair: pair[1])
    span = high[1] - low[1]
    if (name in TILTS and span > 90) or (name == "torso_inclination" and span > 180):
        return MetricStats(**counts, aggregates_withheld="orientation_wrap_risk")
    values = [value for _, value in pairs]
    return MetricStats(
        **counts, minimum=low[1], maximum=high[1], mean=fmean(values), median=median(values),
        range=span, min_frame_index=low[0], max_frame_index=high[0],
    )


def measure(source: MeasurementSource, rules: ReliabilitySettings):
    frames = []
    for frame in source.frames:
        previous = frames[-1] if frames else None
        frames.append(measure_frame(frame, source.width, source.height, rules, previous))
    stats = {name: metric_stats(frames, name) for name in UNITS}
    valid = sum(item.valid_frames for item in stats.values())
    status = "completed" if valid else "insufficient_data"
    if not source.frames_with_pose:
        status = "no_pose_detected"
    summary = MeasurementSummary(
        video_id=source.video_id, status=status, total_frames=source.total_frames,
        frames_processed=len(frames), frames_with_pose=source.frames_with_pose,
        coverage_percent=100 * valid / (len(frames) * len(UNITS)),
        reliability=rules, units=UNITS, statistics=stats,
        warning_frame_counts=Counter(w for f in frames for w in f.quality.warnings),
    )
    return summary, frames
