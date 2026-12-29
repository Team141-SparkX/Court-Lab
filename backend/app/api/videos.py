from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile

from app.schemas.pose import PosePage, PoseSummary
from app.schemas.video import VideoMetadataResponse, VideoUploadResponse
from app.services.pose_service import analyze_pose, get_landmarks
from app.services.video_service import get_metadata, save_video

router = APIRouter(prefix="/videos", tags=["Videos"])


@router.post(
    "/upload",
    status_code=201,
    response_model=VideoUploadResponse,
    summary="Upload an MP4 video",
    responses={
        400: {"description": "Invalid video or duration exceeds the limit"},
        413: {"description": "Video exceeds the configured size limit"},
        415: {"description": "Unsupported extension or media type"},
        500: {"description": "Storage or processing failed"},
    },
)
def upload_video(
    request: Request, file: UploadFile = File(description="One MP4 file (video/mp4)")
) -> VideoUploadResponse:
    """Store a video locally after checking its size and initial MP4 signature.

    Checks the first frame and estimated duration. Defaults are 50 MB and 30 seconds.
    """
    try:
        return save_video(file, request.app.state.settings)
    except OSError:
        raise HTTPException(500, "Unable to store the video.") from None
    finally:
        file.file.close()


@router.get(
    "/{video_id}/metadata",
    summary="Read stored video metadata",
    responses={
        400: {"description": "Invalid video or excessive duration"},
        404: {"description": "Video not found"},
        500: {"description": "Processing failed"},
    },
)
def video_metadata(video_id: UUID, request: Request) -> VideoMetadataResponse:
    """Reopen the uploaded MP4 and check its first frame and estimated duration."""
    return get_metadata(video_id, request.app.state.settings)


@router.post(
    "/{video_id}/pose",
    summary="Detect one person's pose in a stored video",
    responses={
        400: {"description": "Invalid video or excessive duration"},
        404: {"description": "Video not found"},
        500: {"description": "Pose processing failed"},
        429: {"description": "Pose analysis capacity reached"},
        503: {"description": "Pose model unavailable"},
    },
)
def video_pose(
    video_id: UUID, request: Request, frame_step: int | None = Query(None, ge=1)
) -> PoseSummary:
    """Save sampled poses and return counts and the first detection.

    Omit frame_step to target 10 FPS by default. Set it to 1 for every frame.
    Detection rate is the fraction of sampled frames with a detected person.
    """
    slots = request.app.state.pose_slots
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Pose analysis busy. Please try again later.")
    try:
        return analyze_pose(video_id, request.app.state.settings, frame_step)
    finally:
        slots.release()


@router.get(
    "/{video_id}/pose/landmarks",
    summary="Read saved pose landmarks",
    responses={
        404: {"description": "Video or pose results not found"},
        500: {"description": "Unable to read saved pose results"},
    },
)
def pose_landmarks(
    video_id: UUID,
    request: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
) -> PosePage:
    """Page through the latest saved analysis without running inference.

    Offset counts processed records, including frames with no detection.
    """
    return get_landmarks(video_id, request.app.state.settings, offset, limit)
