"""Time-aligned image-plane signals. No decoding, tracking or filesystem access."""
from dataclasses import dataclass
from math import isfinite

import numpy as np

from app.schemas.measurement import MeasurementRecord, MeasurementSource
from app.schemas.phase import Hand, PhaseRules


@dataclass
class Signal:
    times: np.ndarray
    positions: np.ndarray
    speed: np.ndarray
    confidence: np.ndarray
    observed: np.ndarray
    runs: list[tuple[int, int]]
    torso_length: float | None
    support: list[dict]
    spikes: int
    interpolated: int


def smooth(times, positions, radius_ms):
    """Triangular local average over one continuous run, weighted by elapsed time."""
    result = positions.astype(float, copy=True)
    for i, t in enumerate(times):
        a, b = times.searchsorted([t - radius_ms, t + radius_ms + 1])
        weights = np.maximum(0, 1 - np.abs(times[a:b] - t) / radius_ms)
        result[i] = np.average(positions[a:b], axis=0, weights=weights)
    return result


def contiguous_runs(times, valid, gap):
    start = None
    for i, present in enumerate(valid):
        if start is not None and (not present or times[i] - times[i - 1] > gap):
            yield start, i - 1
            start = None
        if present and start is None:
            start = i
    if start is not None:
        yield start, len(times) - 1


def prepare(source: MeasurementSource, record: MeasurementRecord, hand: Hand, rules: PhaseRules):
    frames = record.frames
    if len(source.frames) != len(frames) or source.video_id != record.summary.video_id:
        raise ValueError("Mismatched sources")
    times = np.array([f.timestamp_ms for f in frames], dtype=np.int64)
    if times[0] < 0 or np.any(np.diff(times) <= 0):
        raise ValueError("Invalid sample times")
    count = len(frames)
    positions = np.zeros((count, 2))
    confidence = np.zeros(count)
    lengths, support = [], []
    shoulder, wrist = (12, 16) if hand == "right" else (11, 15)
    threshold = record.summary.reliability.min_visibility
    for i, (pose, frame) in enumerate(zip(source.frames, frames)):
        if (pose.frame_index, pose.timestamp_ms, pose.pose_detected) != (
            frame.frame_index, frame.timestamp_ms, frame.pose_detected
        ):
            raise ValueError("Mismatched samples")
        fields = [f"{hand}_wrist_{suffix}" for suffix in ("x", "y", "speed_px_s", "displacement")]
        fields += [f"{hand}_elbow_angle", "torso_inclination", "left_knee_flexion",
                   "right_knee_flexion", "stance_width_normalised"]
        evidence = {key: frame.measurements.get(key) for key in fields}
        support.append(evidence)
        if not pose.pose_detected:
            continue
        points = {p.landmark_id: p for p in pose.landmarks}
        ids = (11, 12, 23, 24, wrist)
        if any(k not in points for k in ids):
            continue
        quality = 1.0
        pixels = {}
        for key in ids:
            point = points[key]
            if (point.x is None or point.y is None or not 0 <= point.x <= 1
                    or not 0 <= point.y <= 1 or point.visibility is None
                    or not threshold <= point.visibility <= 1
                    or (point.presence is not None and not threshold <= point.presence <= 1)):
                break
            quality = min(quality, point.visibility)
            if point.presence is not None:
                quality = min(quality, point.presence)
            pixels[key] = np.array([point.x * source.width, point.y * source.height])
        if len(pixels) != len(ids):
            continue
        x, y = evidence[fields[0]], evidence[fields[1]]
        if x is None or y is None or not (0 <= x <= source.width and 0 <= y <= source.height):
            continue
        shoulders = (pixels[11] + pixels[12]) / 2
        hips = (pixels[23] + pixels[24]) / 2
        length = float(np.linalg.norm(shoulders - hips))
        if not isfinite(length) or length < max(1, record.summary.reliability.min_separation_pixels):
            continue
        lengths.append(length)
        positions[i] = np.array([x, y]) - (shoulders + hips) / 2
        evidence["wrist_to_playing_shoulder_px"] = float(np.linalg.norm([x, y] - pixels[shoulder]))
        if "narrow_torso_projection" in frame.quality.warnings:
            quality *= 0.9
        if "crossed_torso" in frame.quality.warnings:
            quality *= 0.75
        confidence[i] = quality

    scale = float(np.median(lengths)) if lengths else None
    if scale:
        positions /= scale
    observed = confidence > 0
    spikes = 0
    # A large excursion that immediately doubles back is not sustained movement.
    for i in range(1, count - 1):
        if not observed[i-1:i+2].all() or times[i+1] - times[i-1] > 2 * rules.max_gap_ms:
            continue
        a, b, c = positions[i-1:i+2]
        detour = min(np.linalg.norm(b - a), np.linalg.norm(c - b))
        if detour > rules.min_amplitude / 2 and np.linalg.norm(c - a) < detour * 0.5:
            observed[i] = False
            confidence[i] = 0
            spikes += 1

    valid = np.flatnonzero(observed)
    for left, right in zip(valid, valid[1:]):
        elapsed = times[right] - times[left]
        if right == left + 1 or elapsed > rules.max_gap_ms:
            continue
        for i in range(left + 1, right):
            fraction = (times[i] - times[left]) / elapsed
            positions[i] = positions[left] + fraction * (positions[right] - positions[left])
            confidence[i] = 0.5 * min(confidence[left], confidence[right])

    runs = list(contiguous_runs(times, confidence > 0, rules.max_gap_ms))
    speed = np.zeros(count)
    for start, end in runs:
        region = slice(start, end + 1)
        positions[region] = smooth(times[region], positions[region], rules.smoothing_ms)
        for i in range(start, end + 1):
            a, b = max(start, i - 1), min(end, i + 1)
            if b > a:
                speed[i] = 1000 * np.linalg.norm(positions[b] - positions[a]) / (times[b] - times[a])
    return Signal(times, positions, speed, confidence, observed, runs, scale, support,
                  spikes, int(np.count_nonzero(confidence) - observed.sum()))
