"""Align stored observations and summarise original-time windows."""
from dataclasses import dataclass

import numpy as np

from app.computer_vision.measurements import point_issue
from app.computer_vision.phase_signals import prepare
from app.schemas.evaluation import PhaseFeatures, Policy, Statistics
from app.schemas.phase import Boundary, PhaseResult, VideoInfo
from .rules import CONTACT

TORSO = (11, 12, 23, 24)
KNEES = (23, 24, 25, 26, 27, 28)


@dataclass
class Context:
    phase: PhaseResult
    policy: Policy
    times: np.ndarray
    indices: np.ndarray
    windows: dict
    rows: dict
    values: dict
    quality: dict
    bridged: np.ndarray
    projection: np.ndarray
    summaries: dict

    def point(self, i):
        return Boundary(frame_index=int(self.indices[i]), timestamp_ms=int(self.times[i]))

    def index(self, boundary):
        return int(self.indices.searchsorted(boundary.frame_index))


def validate_alignment(source, record, phase):
    if (source.video_id != phase.video_id or record.summary.video_id != phase.video_id
            or VideoInfo.model_validate(source, from_attributes=True) != phase.video
            or record.summary.total_frames != source.total_frames
            or record.summary.frames_with_pose != source.frames_with_pose):
        raise ValueError("Inconsistent video metadata")
    timestamps = {f.frame_index: f.timestamp_ms for f in source.frames}
    windows = {p.name: p for p in phase.phases if p.name != "unclassified"}
    if len(windows) != sum(p.name != "unclassified" for p in phase.phases):
        raise ValueError("Duplicate movement interval")
    if phase.contact_window:
        if phase.contact_window.name != CONTACT:
            raise ValueError("Invalid contact interval")
        windows[CONTACT] = phase.contact_window
    points = [v for _, v in phase.keyframes if v is not None]
    for interval in [*phase.phases, *([phase.contact_window] if phase.contact_window else [])]:
        if interval.end.timestamp_ms - interval.start.timestamp_ms != interval.duration_ms or interval.duration_ms < 0:
            raise ValueError("Invalid duration")
        points.extend([interval.start, interval.end])
    if any(timestamps.get(p.frame_index) != p.timestamp_ms for p in points):
        raise ValueError("Unmatched phase frame")
    event = phase.keyframes.estimated_contact
    if event and phase.contact_window and not (
        phase.contact_window.start.timestamp_ms <= event.timestamp_ms <= phase.contact_window.end.timestamp_ms
    ):
        raise ValueError("Contact outside its window")
    peak = phase.keyframes.peak_wrist_speed
    if peak:
        name = phase.handedness + "_wrist_speed_px_s"
        row = record.frames[peak.frame_index // source.frame_step]
        if name in peak.measurements and peak.measurements[name] != row.measurements.get(name):
            raise ValueError("Inconsistent saved peak")
    return windows


def robust_series(values):
    """Drop isolated large jumps followed by immediate return. Never fill missing values."""
    x = np.array(values, dtype=float, copy=True)
    for i in range(1, len(x) - 1):
        a, b, c = values[i-1:i+2]
        if not np.isfinite([a, b, c]).all():
            continue
        local = np.asarray(values[max(0, i-3):i+4], dtype=float)
        local = local[np.isfinite(local)]
        scale = np.median(abs(local - np.median(local)))
        if (b - a) * (b - c) > 0 and min(abs(b - a), abs(b - c)) > max(
            6 * scale, 3 * abs(c - a), 0.5 * abs(a + c), 1e-8
        ):
            x[i] = np.nan
    return x


def edge_masks(t):
    span = t[-1] - t[0]
    return t <= t[0] + span / 3, t >= t[-1] - span / 3


def statistics(ctx, ids, name):
    series = ctx.values[name]
    valid = ids[np.isfinite(series[ids])]
    if not len(valid):
        return None
    v, t = series[valid], ctx.times[valid]
    left, right = edge_masks(t)
    start, end = np.median(v[left]), np.median(v[right])
    dt = np.median(t[right]) - np.median(t[left])
    return Statistics(
        valid_count=len(valid), coverage=len(valid) / len(ids),
        measurement_reliability=np.percentile(ctx.quality[name][valid], 25),
        minimum=v.min(), maximum=v.max(), mean=v.mean(), median=np.median(v),
        p10=np.percentile(v, 10), p90=np.percentile(v, 90), range=np.ptp(v),
        start=start, end=end, change=end-start,
        trend_per_s=1000 * (end-start) / dt if dt > 0 else None,
        first=ctx.point(valid[0]), last=ctx.point(valid[-1]), duration_ms=t[-1]-t[0],
    )


def build_context(source, record, phase, policy):
    windows = validate_alignment(source, record, phase)
    hand = phase.handedness
    signal = prepare(source, record, hand, phase.rules)
    indices = np.array([f.frame_index for f in record.frames])
    rows = {k: np.flatnonzero((indices >= w.start.frame_index) & (indices <= w.end.frame_index))
            for k, w in windows.items()}
    n = len(indices)
    confidence = np.zeros((n, 33))
    xy = np.full((n, 33, 2), np.nan)
    projection = np.zeros(n, bool)
    for i, (pose, frame) in enumerate(zip(source.frames, record.frames)):
        if not pose.pose_detected:
            continue
        projection[i] = bool({"crossed_torso", "narrow_torso_projection",
                              f"{hand}_elbow_projection_overlap"}.intersection(frame.quality.warnings))
        for p in pose.landmarks:
            if point_issue(p, record.summary.reliability.min_visibility):
                continue
            confidence[i, p.landmark_id] = min(p.visibility, p.presence if p.presence is not None else 1)
            xy[i, p.landmark_id] = p.x * source.width, p.y * source.height
    values, quality = {}, {}

    def add(name, data, required):
        q = confidence[:, required].min(axis=1)
        values[name] = np.where(q > 0, np.asarray(data, dtype=float), np.nan)
        quality[name] = q

    wrist = 16 if hand == "right" else 15
    elbow = (12, 14, 16) if hand == "right" else (11, 13, 15)
    for key, required in {
        "left_knee_flexion": (23, 25, 27), "right_knee_flexion": (24, 26, 28),
        "stance_width_normalised": (*TORSO, 27, 28), "torso_inclination": TORSO,
        "shoulder_tilt": (11, 12), "hip_tilt": (23, 24),
        "playing_elbow_angle": elbow, "playing_wrist_speed_px_s": (wrist,),
    }.items():
        field = key.replace("playing", hand)
        raw = [f.measurements.get(field) if field not in f.quality.unavailable_metrics else None
               for f in record.frames]
        # Keep the original peak for the explicitly labelled timing comparison.
        add(key, raw if key.endswith("px_s") else robust_series(np.asarray(raw, float)), required)

    left, right = values["left_knee_flexion"], values["right_knee_flexion"]
    add("bilateral_flexion", (left + right) / 2, KNEES)
    add("knee_difference", left - right, KNEES)
    hips = xy[:, [23, 24]].mean(axis=1)
    length = np.linalg.norm(xy[:, [11, 12]].mean(axis=1) - hips, axis=1)
    length[length < max(1, record.summary.reliability.min_separation_pixels)] = np.nan
    for side, key in [("left", 27), ("right", 28)]:
        for axis, dim in enumerate("xy"):
            add(f"{side}_ankle_{dim}", (xy[:, key, axis] - hips[:, axis]) / length, (*TORSO, key))
    for dim, col in enumerate(("wrist_x", "wrist_y")):
        add(col, np.where(signal.observed, signal.positions[:, dim], np.nan), (*TORSO, wrist))
    speed = np.full(n, np.nan)
    for a, b in signal.runs:
        if b > a:
            speed[a:b+1] = signal.speed[a:b+1]
    add("relative_speed", np.where(signal.observed, speed, np.nan), (*TORSO, wrist))

    ctx = Context(phase, policy, signal.times, indices, windows, rows, values, quality,
                  ~signal.observed & (signal.confidence > 0), projection, {})
    for name, ids in rows.items():
        stats, flags = {}, []
        for metric in values:
            result = statistics(ctx, ids, metric)
            if result is None:
                continue
            if ((metric.endswith("tilt") and result.range > 90)
                    or (metric == "torso_inclination" and result.range > 180)):
                flags.append(metric + "_wrap")
                continue
            stats[metric] = result
        ctx.summaries[name] = PhaseFeatures(interval=windows[name], statistics=stats, warnings=flags)
    return ctx
