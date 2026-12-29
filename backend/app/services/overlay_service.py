import hashlib
from contextlib import contextmanager
from math import isclose
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

import cv2
from fastapi import HTTPException

from app.computer_vision.overlay_encoder import (
    EncoderUnavailable, encode_mp4, matches_signature, verify_output,
)
from app.computer_vision.skeleton_renderer import match_frame, reliable_points, render_skeleton
from app.computer_vision.video_processor import iter_frames
from app.core.config import Settings
from app.schemas.overlay import OverlaySummary
from app.services.pose_service import load_pose
from app.services.video_service import get_metadata


def pose_signature(data: bytes):
    return "courtlab-pose-" + hashlib.sha256(data).hexdigest()


def current_signature(video_id, settings):
    path = settings.pose_output_dir / f"{video_id}.json"
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Pose results not found.")
    return pose_signature(path.read_bytes())


def source_data(video_id, settings):
    pose, data = load_pose(video_id, settings)
    source = get_metadata(video_id, settings)
    if (
        (source.width, source.height) != (pose.width, pose.height)
        or source.frame_count != pose.total_frames
        or not isclose(source.fps, pose.fps)
    ):
        raise HTTPException(409, "Pose results do not match this video.")
    return source, pose, pose_signature(data)


def annotate(frame, index, pose, settings):
    points, kind = match_frame(
        pose, index, settings.pose_min_visibility, settings.overlay_interpolation_enabled
    )
    return render_skeleton(frame, points), kind


@contextmanager
def overlay_errors():
    try:
        yield
    except HTTPException:
        raise
    except EncoderUnavailable:
        raise HTTPException(503, "FFmpeg with libx264 is unavailable.") from None
    except Exception:
        raise HTTPException(500, "Unable to process the skeleton overlay.") from None


def preview(video_id: UUID, index: int, settings: Settings):
    with overlay_errors():
        source, pose, _ = source_data(video_id, settings)
        if index >= source.frame_count:
            raise HTTPException(422, "Frame index is outside the video.")
        path = settings.upload_dir / f"{video_id}.mp4"
        with iter_frames(path) as frames:
            for number, _, frame in frames:
                if number == index:
                    image, kind = annotate(frame, number, pose, settings)
                    ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 95])
                    if not ok:
                        raise RuntimeError("JPEG encoding failed")
                    return jpeg.tobytes(), kind
        raise HTTPException(400, "Requested frame could not be decoded.")


def generate_overlay(video_id: UUID, settings: Settings) -> OverlaySummary:
    with overlay_errors():
        source, pose, signature = source_data(video_id, settings)
        path = settings.upload_dir / f"{video_id}.mp4"
        if not any(reliable_points(f.landmarks, settings.pose_min_visibility) for f in pose.frames):
            raise HTTPException(400, "No reliable body landmarks available for an overlay.")
        folder = settings.overlay_output_dir
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / path.name
        if folder.samefile(settings.upload_dir) or target.is_symlink():
            raise HTTPException(500, "Invalid overlay storage location.")
        count = drawn = interpolated = 0
        with NamedTemporaryFile(dir=folder, suffix=".tmp", delete_on_close=False) as temp:
            temp.close()
            output = Path(temp.name)
            with iter_frames(path) as frames, encode_mp4(output, source, signature) as pipe:
                for index, _, frame in frames:
                    if frame.shape != (source.height, source.width, 3):
                        raise HTTPException(400, "Video dimensions changed during decoding.")
                    image, kind = annotate(frame, index, pose, settings)
                    pipe.write(memoryview(image))
                    count += 1
                    drawn += kind != "none"
                    interpolated += kind == "interpolated"
            if count != source.frame_count:
                raise HTTPException(400, "Unable to decode all video frames.")
            result = verify_output(output, source, signature)
            summary = OverlaySummary(
                video_id=video_id,
                width=result["width"],
                height=result["height"],
                fps=result["fps"],
                total_frames=count,
                frames_with_overlay=drawn,
                frames_without_overlay=count - drawn,
                interpolated_frames=interpolated,
                duration_seconds=result["duration_seconds"],
                overlay_url=f"/api/v1/videos/{video_id}/overlay",
            )
            if signature != current_signature(video_id, settings):
                raise HTTPException(409, "Pose results changed. Generate the overlay again.")
            output.replace(target)
            return summary


def overlay_file(video_id: UUID, settings: Settings) -> Path:
    with overlay_errors():
        video = settings.upload_dir / f"{video_id}.mp4"
        path = settings.overlay_output_dir / video.name
        if video.is_symlink() or not video.is_file():
            raise HTTPException(404, "Video not found.")
        if path.is_symlink() or not path.is_file():
            raise HTTPException(404, "Overlay not found.")
        if not matches_signature(path, current_signature(video_id, settings)):
            raise HTTPException(409, "Overlay is outdated. Generate it again.")
        return path
