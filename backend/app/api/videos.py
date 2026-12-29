from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from app.schemas.video import VideoUploadResponse
from app.services.video_service import save_video

router = APIRouter(prefix="/videos", tags=["Videos"])


@router.post(
    "/upload",
    status_code=201,
    response_model=VideoUploadResponse,
    summary="Upload an MP4 video",
    responses={
        400: {"description": "Empty file, invalid filename or invalid MP4 signature"},
        413: {"description": "Video exceeds the configured size limit"},
        415: {"description": "Unsupported extension or media type"},
        500: {"description": "Video storage failed"},
    },
)
def upload_video(
    request: Request, file: UploadFile = File(description="One MP4 file (video/mp4)")
) -> VideoUploadResponse:
    """Store a video locally after checking its size and initial MP4 signature.

    The default limit is 50 MB. This does not check decodability or duration.
    """
    try:
        return save_video(file, request.app.state.settings)
    except OSError:
        raise HTTPException(500, "Unable to store the video.") from None
    finally:
        file.file.close()
