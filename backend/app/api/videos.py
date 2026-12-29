from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from app.schemas.video import VideoMetadataResponse, VideoUploadResponse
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
