from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from fastapi import HTTPException

from app.computer_vision.measurements import measure
from app.core.config import Settings
from app.schemas.measurement import (
    MeasurementRecord, MeasurementSource, MeasurementSummary, ReliabilitySettings,
)
from app.services.pose_service import current_signature, pose_signature, read_pose_bytes


def check_source(video_id, settings, fingerprint):
    if current_signature(video_id, settings) != fingerprint:
        raise HTTPException(409, "Pose results changed. Recalculate measurements.")


def generate_measurements(video_id: UUID, settings: Settings) -> MeasurementSummary:
    data = read_pose_bytes(video_id, settings)
    try:
        source = MeasurementSource.model_validate_json(data, strict=True)
        if source.video_id != video_id:
            raise ValueError("Unexpected video ID")
        rules = ReliabilitySettings(
            min_visibility=settings.measurement_min_visibility,
            min_separation_pixels=min(source.width, source.height) * settings.measurement_min_separation_ratio,
            max_wrist_gap_ms=settings.measurement_max_wrist_gap_ms,
        )
        summary, frames = measure(source, rules)
        record = MeasurementRecord(
            schema_version=1, source_fingerprint=pose_signature(data), summary=summary, frames=frames,
        )
        folder = settings.measurement_output_dir
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{video_id}.json"
        if folder.samefile(settings.pose_output_dir) or target.is_symlink():
            raise ValueError("Invalid output location")
        with NamedTemporaryFile(
            "w", encoding="utf-8", dir=folder, suffix=".tmp", delete_on_close=False
        ) as output:
            output.write(record.model_dump_json())
            output.close()
            check_source(video_id, settings, record.source_fingerprint)
            Path(output.name).replace(target)
        return summary
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(500, "Unable to calculate 2D measurements.") from None


def read_measurements(video_id: UUID, settings: Settings) -> MeasurementRecord:
    video = settings.upload_dir / f"{video_id}.mp4"
    path = settings.measurement_output_dir / f"{video_id}.json"
    try:
        if video.is_symlink() or not video.is_file():
            raise HTTPException(404, "Video not found.")
        if path.is_symlink() or not path.is_file():
            raise HTTPException(404, "Measurements not found.")
        record = MeasurementRecord.model_validate_json(path.read_bytes(), strict=True)
        if record.summary.video_id != video_id:
            raise ValueError("Unexpected video ID")
        check_source(video_id, settings, record.source_fingerprint)
        return record
    except HTTPException:
        raise
    except (OSError, ValueError):
        raise HTTPException(500, "Unable to read saved measurements.") from None
