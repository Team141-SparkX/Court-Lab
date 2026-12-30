"""One recording at a time, retaining original timestamps and validity."""
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5

import cv2
import numpy as np

from app.computer_vision.measurements import measure
from app.computer_vision.pose_processor import iter_poses
from app.computer_vision.video_processor import extract_metadata, open_video
from app.schemas.measurement import MeasurementRecord, MeasurementSource, ReliabilitySettings
from app.schemas.pose import NAMES, StoredPose
from app.services.pose_service import make_frame, pose_signature

from .dataset import DATA, destination, verify, write


def inspect_video(path):
    if not path.stat().st_size:
        raise ValueError("Empty recording")
    meta = extract_metadata(path, max_duration_seconds=3600)
    count = 0
    with open_video(path) as capture:
        code = int(capture.get(cv2.CAP_PROP_FOURCC))
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if frame is None or frame.shape[:2] != (meta["height"], meta["width"]):
                raise ValueError("Invalid frame")
            count += 1
    if count != meta["frame_count"]:
        raise ValueError(f"Incomplete decoding: {count}/{meta['frame_count']}")
    return dict(**meta, codec=code.to_bytes(4, "little").decode("ascii", "replace"),
                decoded=count, aspect_ratio=meta["width"]/meta["height"], integrity="decoded")


def validate(rows, root=DATA):
    seen = set()
    for row in rows:
        row["validation"] = "rejected"
        row.pop("error", None)
        try:
            path = destination(row, root)
            digest = verify(path, row)
            if digest in seen:
                raise ValueError("Duplicate recording")
            row["video"] = inspect_video(path)
            row.update(checksum=digest, download="complete", validation="accepted")
            seen.add(digest)
        except (OSError, ValueError, cv2.error, KeyError) as error:
            row["error"] = str(error)
    return [r for r in rows if r["validation"] == "accepted"]


POSE_VERSION = "v1"  # Bump when changing inference or frame construction.


def poses(row, settings, root=DATA):
    path = destination(row, root)
    if row["validation"] != "accepted" or verify(path, row) != row["checksum"]:
        raise ValueError("Unverified video")
    model = settings.pose_model_path
    model_id = sha256(model.read_bytes()).hexdigest()
    uid = uuid5(NAMESPACE_URL, row["source_url"] + row["checksum"] + model_id + ":" + POSE_VERSION)
    cache = root / "interim" / f"{uid}.json"
    meta = row["video"]
    if cache.is_file():
        try:
            saved = StoredPose.model_validate_json(cache.read_bytes(), strict=True)
            if saved.video_id == uid and saved.frames_processed == meta["decoded"]:
                return saved
        except ValueError:
            pass
    with iter_poses(path, model, 1) as stream:
        frames = [make_frame(i, t, points) for i, t, points in stream]
    n = len(frames)
    if n != meta["decoded"]:
        raise ValueError("Truncated inference")
    detected = sum(f.pose_detected for f in frames)
    pose = StoredPose(schema_version=1, video_id=uid, width=meta["width"], height=meta["height"],
                      fps=meta["fps"], total_frames=n, duration_seconds=meta["duration_seconds"],
                      sampling_mode="explicit", frame_step=1, effective_fps=meta["fps"],
                      frames_processed=n, frames_with_pose=detected, frames_without_pose=n-detected,
                      detection_rate=detected/n, target_fps=None, model=model_id, frames=frames)
    write(cache, pose.model_dump(mode="json"))
    return pose


def measurements(pose, settings):
    raw = pose.model_dump_json().encode()
    source = MeasurementSource.model_validate_json(raw, strict=True)
    rules = ReliabilitySettings(
        min_visibility=settings.measurement_min_visibility,
        min_separation_pixels=min(source.width, source.height) * settings.measurement_min_separation_ratio,
        max_wrist_gap_ms=settings.measurement_max_wrist_gap_ms,
    )
    summary, frames = measure(source, rules)
    return source, MeasurementRecord(schema_version=1, source_fingerprint=pose_signature(raw),
                                     summary=summary, frames=frames)


def normalise(pose, rules):
    n = len(pose.frames)
    xy = np.full((n, 33, 2), np.nan)
    confidence = np.zeros((n, 33))
    visibility = np.full_like(confidence, np.nan)
    for i, frame in enumerate(pose.frames):
        for p in frame.landmarks:
            j = p.landmark_id
            visibility[i, j] = p.visibility
            c = min(p.visibility or 0, p.presence if p.presence is not None else 1)
            if 0 <= c <= 1:
                confidence[i, j] = c
            if rules.min_visibility <= c <= 1 and 0 <= p.x <= 1 and 0 <= p.y <= 1:
                xy[i, j] = p.x * pose.width, p.y * pose.height
    hips = xy[:, [23, 24]].mean(axis=1)
    lengths = np.linalg.norm(xy[:, [11, 12]].mean(axis=1) - hips, axis=1)
    lengths[lengths < max(1, rules.min_separation_pixels)] = np.nan
    coords = (xy - hips[:, None]) / lengths[:, None, None]
    return dict(xy=coords, confidence=confidence, visibility=visibility,
                mask=np.isfinite(coords).all(axis=2),
                times=np.array([f.timestamp_ms for f in pose.frames], dtype=float))


def resample(sequence, length=32, max_gap_ms=150):
    times, xy = sequence["times"], sequence["xy"]
    if (length < 2 or max_gap_ms <= 0 or len(times) < 2 or not np.isfinite(times).all()
            or (np.diff(times) <= 0).any()):
        raise ValueError("Invalid sequence timing")
    target = np.linspace(times[0], times[-1], length)
    out = np.full((length, 33, 2), np.nan)
    confidence = np.zeros((length, 33))
    interpolated = np.zeros((length, 33), bool)
    for j in range(33):
        valid = np.flatnonzero(sequence["mask"][:, j] & np.isfinite(xy[:, j]).all(axis=1))
        for i, (t, k) in enumerate(zip(target, np.searchsorted(times[valid], target))):
            if k < len(valid) and times[valid[k]] == t:
                a = valid[k]
                out[i, j], confidence[i, j] = xy[a, j], sequence["confidence"][a, j]
            elif 0 < k < len(valid):
                a, b = valid[k-1:k+1]
                span = times[b] - times[a]
                if span <= max_gap_ms:
                    out[i, j] = xy[a, j] + (xy[b, j]-xy[a, j]) * ((t-times[a])/span)
                    confidence[i, j] = min(sequence["confidence"][[a, b], j])
                    interpolated[i, j] = True
    return dict(xy=out, times=target, confidence=confidence, interpolated=interpolated,
                mask=np.isfinite(out).all(axis=2))


def quality(pose, seq, hand):
    visibility = {}
    for j in (13, 14, 15, 16, 25, 26, 27, 28):
        values = seq["visibility"][:, j]
        values = values[np.isfinite(values)]
        visibility[NAMES[j]] = float(np.median(values)) if len(values) else None
    return dict(pose_coverage=pose.detection_rate, visibility=visibility,
                playing_wrist=visibility.get(hand+"_wrist"),
                missing_fraction=float(np.isnan(seq["visibility"]).mean()),
                invalid_fraction=float(1-seq["mask"].mean()))
