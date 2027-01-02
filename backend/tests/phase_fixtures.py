"""Analytic 2D fixture: rest, reach back, quick sweep, slower return and rest."""
import math
from uuid import uuid4

import numpy as np

from app.computer_vision.measurements import measure
from app.schemas.measurement import (
    ImagePoint, MeasurementRecord, MeasurementSource, ReliabilitySettings, SourceFrame,
)
from app.schemas.pose import NAMES
from app.services.pose_service import pose_signature


def trajectory(ms):
    # Smooth half-cosines. The main sweep is centred at 1275 ms.
    for a, b, start, end in [(400, 1050, 0.15, -1), (1050, 1500, -1, 1),
                             (1600, 2300, 1, 0.15)]:
        if a <= ms <= b:
            return start + (end - start) * (1 - math.cos(math.pi * (ms - a) / (b - a))) / 2
    return 1 if 1500 < ms < 1600 else 0.15


def clip(hand="right", mirror=1, width=800, height=600, fps=30, step=1,
         motion=trajectory, times=None, missing=(), weak=(), translation=0, uid=None,
         wrist_height=None):
    if times is None:
        times = np.arange(0, 2650, 1000 * step / fps).round().astype(int).tolist()
    scale = min(width, height) * 0.16
    wrist, elbow = (16, 14) if hand == "right" else (15, 13)
    frames = []
    for i, ms in enumerate(times):
        shift = translation * ms / 2650
        x = motion(ms)
        coords = {
            11: (-0.35, -0.5), 12: (0.35, -0.5), 23: (-0.25, 0.5), 24: (0.25, 0.5),
            13: (-0.5, 0), 14: (0.5, 0), 15: (-0.6, 0.25), 16: (0.6, 0.25),
            25: (-0.25, 1.1), 26: (0.25, 1.1), 27: (-0.4, 1.7), 28: (0.4, 1.7),
        }
        coords[wrist] = (x, wrist_height(ms) if wrist_height else 0.25)
        coords[elbow] = (x / 2, -0.12)
        points = [
            ImagePoint(landmark_id=k, name=NAMES[k], x=0.5 + (mirror * u + shift) * scale / width,
                       y=0.5 + v * scale / height, visibility=0.1 if k == wrist and i in weak else 0.95)
            for k, (u, v) in coords.items() if k != wrist or i not in missing
        ]
        frames.append(SourceFrame(frame_index=i * step, timestamp_ms=ms,
                                  pose_detected=True, landmarks=points))
    count = len(frames)
    source = MeasurementSource(
        schema_version=1, video_id=uid or uuid4(), width=width, height=height, fps=fps,
        total_frames=count * step, duration_seconds=(times[-1] + 1000 * step / fps) / 1000,
        frames_processed=count, frames_with_pose=count, frames_without_pose=0, detection_rate=1,
        sampling_mode="explicit", effective_fps=fps / step, frame_step=step, frames=frames,
    )
    summary, results = measure(source, ReliabilitySettings(
        min_visibility=0.6, min_separation_pixels=0.025 * min(width, height), max_wrist_gap_ms=200
    ))
    data = source.model_dump_json().encode()
    return source, MeasurementRecord(schema_version=1, source_fingerprint=pose_signature(data),
                                    summary=summary, frames=results)
