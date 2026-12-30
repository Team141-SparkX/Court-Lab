import hashlib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from fastapi import HTTPException

from app.computer_vision.phase_detection import detect_phases
from app.core.config import Settings
from app.schemas.measurement import MeasurementRecord, MeasurementSource
from app.schemas.phase import Hand, PhaseResult, PhaseRules, VideoInfo
from app.services.pose_service import pose_signature, read_pose_bytes

VERSION = "forehand-2d-v1"
LIMITATIONS = [
    "Assumes one intended forehand. Stroke type and handedness are not inferred.",
    "2D wrist motion depends on the camera and may include tracking errors.",
    "Estimated contact is a motion proxy. No ball or racket impact is observed.",
    "Reliability is a heuristic evidence score, not a probability or technique rating.",
]


@contextmanager
def phase_errors():
    try:
        yield
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(500, "Unable to process saved phase analysis data.") from None


def inputs(video_id, settings):
    pose = read_pose_bytes(video_id, settings)
    path = settings.measurement_output_dir / f"{video_id}.json"
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Measurements not found.")
    data = path.read_bytes()
    return pose, data, pose_signature(pose), hashlib.sha256(data).hexdigest()


def folder_for(video_id, settings):
    folder = settings.phase_output_dir / str(video_id)
    if folder.is_symlink() or folder.resolve().parent != settings.phase_output_dir:
        raise ValueError("Invalid phase location")
    return folder


def generate_phases(video_id: UUID, settings: Settings, hand: Hand) -> PhaseResult:
    with phase_errors():
        pose, data, pose_id, measurement_id = inputs(video_id, settings)
        record = MeasurementRecord.model_validate_json(data, strict=True)
        if record.source_fingerprint != pose_id:
            raise HTTPException(409, "Pose results changed. Recalculate measurements first.")
        source = MeasurementSource.model_validate_json(pose, strict=True)
        if record.summary.video_id != video_id or source.video_id != video_id:
            raise ValueError("Unexpected video ID")
        rules = PhaseRules(**{
            key: getattr(settings, f"phase_{key}") for key in PhaseRules.model_fields
        })
        outcome = detect_phases(source, record, hand, rules)
        result = PhaseResult(
            **outcome.model_dump(), schema_version=1, algorithm_version=VERSION,
            handedness=hand, video_id=video_id, analyzed_at=datetime.now(timezone.utc),
            source_pose=pose_id, source_measurement=measurement_id,
            video=VideoInfo.model_validate(source, from_attributes=True),
            rules=rules, limitations=LIMITATIONS,
        )
        folder = folder_for(video_id, settings)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{hand}.json"
        if target.is_symlink():
            raise ValueError("Invalid output file")
        with NamedTemporaryFile(
            "w", encoding="utf-8", dir=folder, suffix=".tmp", delete_on_close=False
        ) as output:
            output.write(result.model_dump_json())
            output.close()
            if inputs(video_id, settings)[2:] != (pose_id, measurement_id):
                raise HTTPException(409, "Inputs changed during phase detection. Retry analysis.")
            Path(output.name).replace(target)
        return result


def read_phases(video_id: UUID, settings: Settings, hand: Hand | None) -> PhaseResult:
    with phase_errors():
        _, _, pose_id, measurement_id = inputs(video_id, settings)
        side, data = phase_bytes(video_id, settings, hand)
        result = PhaseResult.model_validate_json(data, strict=True)
        if result.video_id != video_id or result.handedness != side:
            raise ValueError("Invalid saved result identity")
        if result.source_pose != pose_id or result.source_measurement != measurement_id:
            raise HTTPException(409, "Source data changed. Refresh measurements and phases.")
        return result


def phase_bytes(video_id, settings, hand):
    folder = folder_for(video_id, settings)
    choices = [side for side in ("right", "left") if hand in (None, side)
               and (folder / f"{side}.json").is_file()]
    if not choices:
        raise HTTPException(404, "Phase results not found.")
    if len(choices) > 1:
        raise HTTPException(409, "Choose handedness=left or handedness=right.")
    path = folder / f"{choices[0]}.json"
    if path.is_symlink():
        raise ValueError("Invalid result file")
    return choices[0], path.read_bytes()
