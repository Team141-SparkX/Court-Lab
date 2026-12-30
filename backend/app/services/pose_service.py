import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from fastapi import HTTPException

from app.computer_vision.pose_processor import ModelUnavailable, iter_poses
from app.computer_vision.video_processor import InvalidVideo
from app.core.config import Settings
from app.schemas.pose import (
    NAMES, Landmark, PoseFrame, PosePage, PoseStats, PoseSummary, StoredPose,
)
from app.services.video_service import get_metadata


def make_frame(index, timestamp, points):
    return PoseFrame(
        frame_index=index,
        timestamp_ms=timestamp,
        pose_detected=bool(points),
        landmarks=[
            Landmark(
                landmark_id=i,
                name=NAMES[i],
                x=point.x,
                y=point.y,
                z=point.z,
                visibility=getattr(point, "visibility", None),
                presence=getattr(point, "presence", None),
            )
            for i, point in enumerate(points)
        ],
    )


def automatic_step(fps: float, target_fps: int) -> int:
    return max(1, round(fps / target_fps))


def write_analysis(output, metadata, settings, frame_step):
    automatic = frame_step is None
    if automatic:
        frame_step = automatic_step(metadata.fps, settings.pose_target_fps)
    path = settings.upload_dir / f"{metadata.video_id}.mp4"
    processed = detected = 0
    first = None
    previous = -1
    # Write one frame at a time. Counts become available after the iterator closes.
    output.write('{"frames":[')
    with iter_poses(path, settings.pose_model_path, frame_step) as poses:
        for index, timestamp, points in poses:
            if index != processed * frame_step or timestamp <= previous:
                raise InvalidVideo("Invalid video frame sequence.")
            previous = timestamp
            frame = make_frame(index, timestamp, points)
            if processed:
                output.write(",")
            output.write(frame.model_dump_json())
            processed += 1
            if frame.pose_detected:
                detected += 1
                if first is None:
                    first = frame

    if not processed:
        raise InvalidVideo("Video contains no readable frames.")
    stats = PoseStats(
        video_id=metadata.video_id,
        total_frames=metadata.frame_count,
        duration_seconds=metadata.duration_seconds,
        sampling_mode="automatic" if automatic else "explicit",
        frame_step=frame_step,
        effective_fps=metadata.fps / frame_step,
        frames_processed=processed,
        frames_with_pose=detected,
        frames_without_pose=processed - detected,
        detection_rate=detected / processed,
    )
    details = dict(
        schema_version=1,
        width=metadata.width,
        height=metadata.height,
        fps=metadata.fps,
        target_fps=settings.pose_target_fps if automatic else None,
        model=settings.pose_model_path.name,
        **stats.model_dump(mode="json"),
    )
    output.write("]," + json.dumps(details, allow_nan=False)[1:])
    return PoseSummary(
        **stats.model_dump(),
        status="completed" if first else "no_pose_detected",
        landmark_count=len(first.landmarks) if first else 0,
        first_pose=first,
        message=(
            "Pose detection completed successfully"
            if first else "No pose detected. Please upload a clearer video with the full body visible."
        ),
    )


def analyze_pose(video_id: UUID, settings: Settings, frame_step: int | None) -> PoseSummary:
    metadata = get_metadata(video_id, settings)
    folder = settings.pose_output_dir
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            "w", encoding="utf-8", dir=folder, suffix=".tmp", delete_on_close=False
        ) as output:
            summary = write_analysis(output, metadata, settings, frame_step)
            output.close()
            Path(output.name).replace(folder / f"{video_id}.json")
        return summary
    except ModelUnavailable:
        raise HTTPException(503, "Pose model unavailable.") from None
    except InvalidVideo as error:
        raise HTTPException(400, str(error)) from None
    except Exception:
        raise HTTPException(500, "Unable to process video poses.") from None


def pose_signature(data: bytes):
    return "courtlab-pose-" + hashlib.sha256(data).hexdigest()


def current_signature(video_id, settings):
    path = settings.pose_output_dir / f"{video_id}.json"
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Pose results not found.")
    return pose_signature(path.read_bytes())


def read_pose_bytes(video_id: UUID, settings: Settings) -> bytes:
    video = settings.upload_dir / f"{video_id}.mp4"
    path = settings.pose_output_dir / f"{video_id}.json"
    try:
        if video.is_symlink() or not video.is_file():
            raise HTTPException(404, "Video not found.")
        if path.is_symlink() or not path.is_file():
            raise HTTPException(404, "Pose results not found.")
        return path.read_bytes()
    except OSError:
        raise HTTPException(500, "Unable to read saved pose results.") from None


def load_pose(video_id: UUID, settings: Settings) -> tuple[StoredPose, bytes]:
    data = read_pose_bytes(video_id, settings)
    try:
        stored = StoredPose.model_validate_json(data, strict=True)
        if stored.video_id != video_id:
            raise ValueError("Unexpected video ID")
    except (OSError, ValueError):
        raise HTTPException(500, "Unable to read saved pose results.") from None
    return stored, data


def get_landmarks(video_id: UUID, settings: Settings, offset: int, limit: int) -> PosePage:
    stored, _ = load_pose(video_id, settings)
    return PosePage(
        video_id=video_id,
        total_processed_frames=stored.frames_processed,
        offset=offset,
        limit=limit,
        frames=stored.frames[offset:offset + limit],
    )
