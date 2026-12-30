from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Path, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse

from app.schemas.measurement import MeasurementPage, MeasurementSummary
from app.schemas.overlay import OverlaySummary
from app.schemas.phase import Hand, KeyFrameResponse, PhaseRequest, PhaseResult
from app.schemas.pose import PosePage, PoseSummary
from app.schemas.video import VideoMetadataResponse, VideoUploadResponse
from app.services.measurement_service import generate_measurements, read_measurements
from app.services.overlay_service import generate_overlay, overlay_file, preview
from app.services.phase_service import generate_phases, read_phases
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


@router.get(
    "/{video_id}/overlay/frame/{frame_index}",
    summary="Preview a skeleton on one source frame",
    response_class=Response,
    responses={
        200: {"content": {"image/jpeg": {}}, "description": "JPEG with X-Overlay-Source header"},
        404: {"description": "Missing video or pose results"},
    },
)
def overlay_preview(video_id: UUID, request: Request, frame_index: int = Path(ge=0)):
    """Use a zero-based index. X-Overlay-Source is detected, interpolated or none."""
    image, kind = preview(video_id, frame_index, request.app.state.settings)
    return Response(image, media_type="image/jpeg", headers={
        "X-Overlay-Source": kind, "Cache-Control": "no-store",
    })


@router.post(
    "/{video_id}/overlay",
    summary="Generate a silent H.264 skeleton overlay",
    responses={
        400: {"description": "No reliable landmarks or incomplete video"},
        404: {"description": "Missing video or pose results"},
        409: {"description": "Pose data changed or does not match"},
        429: {"description": "Overlay generation busy"},
        503: {"description": "Encoder unavailable"},
    },
)
def create_overlay(video_id: UUID, request: Request) -> OverlaySummary:
    """Use saved landmarks only. Counts include interpolated frames in frames_with_overlay."""
    state = request.app.state
    with state.overlay_lock:
        busy = len(state.overlay_jobs) >= state.settings.max_concurrent_overlay_jobs
        if busy or video_id in state.overlay_jobs:
            raise HTTPException(429, "Overlay generation busy. Please try again later.")
        state.overlay_jobs.add(video_id)
    try:
        return generate_overlay(video_id, state.settings)
    finally:
        with state.overlay_lock:
            state.overlay_jobs.remove(video_id)


@router.get(
    "/{video_id}/overlay",
    summary="Play or download the current annotated MP4",
    response_class=FileResponse,
    responses={
        200: {"content": {"video/mp4": {}}, "description": "Annotated video"},
        206: {"description": "Requested byte range"},
        404: {"description": "Missing overlay, source or pose results"},
        409: {"description": "Overlay outdated"},
        416: {"description": "Range outside video"},
    },
)
def play_overlay(video_id: UUID, request: Request, download: bool = False):
    """Serve the saved MP4 inline with byte ranges, or use download=true."""
    path = overlay_file(video_id, request.app.state.settings)
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=f"{video_id}-overlay.mp4",
        content_disposition_type="attachment" if download else "inline",
        headers={"Cache-Control": "private, no-store"},
    )


MEASUREMENT_ERRORS = {
    404: {"description": "Video, pose data or requested result unavailable"},
    409: {"description": "Pose results changed. Recalculate measurements."},
    500: {"description": "Invalid data or measurement processing failure"},
}


@router.post(
    "/{video_id}/measurements",
    summary="Calculate approximate 2D image-plane measurements",
    responses=MEASUREMENT_ERRORS,
)
def calculate_measurements(video_id: UUID, request: Request) -> MeasurementSummary:
    """Measure stored pose frames only. Coverage describes available values, not accuracy."""
    return generate_measurements(video_id, request.app.state.settings)


@router.get(
    "/{video_id}/measurements",
    summary="Read saved 2D movement statistics",
    responses=MEASUREMENT_ERRORS,
)
def measurement_summary(video_id: UUID, request: Request) -> MeasurementSummary:
    """Return saved statistics, units and reliability settings without recalculation."""
    return read_measurements(video_id, request.app.state.settings).summary


@router.get(
    "/{video_id}/measurements/frames",
    summary="Read approximate 2D measurements by page or original frame index",
    responses=MEASUREMENT_ERRORS,
)
def measurement_frames(
    video_id: UUID,
    request: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    frame_index: int | None = Query(None, ge=0),
) -> MeasurementPage:
    """Offset counts processed records. An exact frame_index overrides pagination.

    Unsampled indices return an empty list. Null values have per-metric reason codes.
    """
    frames = read_measurements(video_id, request.app.state.settings).frames
    if frame_index is not None:
        offset = next((i for i, f in enumerate(frames) if f.frame_index == frame_index), len(frames))
        limit = 1
    return MeasurementPage(
        video_id=video_id, total_processed_frames=len(frames), offset=offset, limit=limit,
        frames=frames[offset:offset + limit],
    )


PHASE_ERRORS = {
    404: {"description": "Video, input analysis or requested phase result missing"},
    409: {"description": "Stale data or handedness selection required"},
    500: {"description": "Invalid saved data or phase processing failed"},
}


@router.post(
    "/{video_id}/phases",
    summary="Estimate movement phases for one intended forehand",
    responses={**PHASE_ERRORS, 429: {"description": "Analysis already running for this video"}},
)
def calculate_phases(video_id: UUID, body: PhaseRequest, request: Request) -> PhaseResult:
    """Supply anatomical handedness. Uses saved pose and measurement samples only.

    Contact is a motion-based estimate. Reliability describes heuristic support.
    Ambiguous, insufficient-data and no-swing outcomes return HTTP 200.
    """
    state = request.app.state
    with state.phase_lock:
        if video_id in state.phase_jobs:
            raise HTTPException(429, "Phase detection is already running for this video.")
        state.phase_jobs.add(video_id)
    try:
        return generate_phases(video_id, state.settings, body.handedness)
    finally:
        with state.phase_lock:
            state.phase_jobs.remove(video_id)


@router.get("/{video_id}/phases", summary="Read the saved forehand timeline", responses=PHASE_ERRORS)
def phase_timeline(video_id: UUID, request: Request, handedness: Hand | None = None) -> PhaseResult:
    """Select handedness if both results exist. Times are original sample milliseconds."""
    return read_phases(video_id, request.app.state.settings, handedness)


@router.get(
    "/{video_id}/phases/keyframes", summary="Read saved forehand key frames", responses=PHASE_ERRORS
)
def phase_keyframes(
    video_id: UUID, request: Request, handedness: Hand | None = None
) -> KeyFrameResponse:
    """Return supported landmarks in time. Missing events are null."""
    result = read_phases(video_id, request.app.state.settings, handedness)
    return KeyFrameResponse.model_validate(result, from_attributes=True)
