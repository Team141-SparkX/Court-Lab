from pathlib import Path, PureWindowsPath
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile

from app.computer_vision.video_processor import InvalidVideo, extract_metadata
from app.core.config import Settings
from app.schemas.video import VideoMetadataResponse, VideoUploadResponse

CHUNK_SIZE = 64 * 1024


def read_metadata(path: Path, video_id: UUID, settings: Settings) -> VideoMetadataResponse:
    try:
        data = extract_metadata(path, settings.max_video_duration_seconds)
        return VideoMetadataResponse(video_id=video_id, **data)
    except FileNotFoundError:
        raise HTTPException(404, "Video not found.") from None
    except InvalidVideo as error:
        raise HTTPException(400, str(error)) from None
    except Exception:
        raise HTTPException(500, "Unable to process the video.") from None


def get_metadata(video_id: UUID, settings: Settings) -> VideoMetadataResponse:
    path = settings.upload_dir / f"{video_id}.mp4"
    if path.is_symlink():
        raise HTTPException(404, "Video not found.")
    return read_metadata(path, video_id, settings)


def save_video(upload: UploadFile, settings: Settings) -> VideoUploadResponse:
    # Handle both slash styles independently of the server operating system.
    name = PureWindowsPath(upload.filename or "").name.strip()
    if not name or name in {".", ".."} or not name.isprintable():
        raise HTTPException(400, "Provide a valid filename.")
    if PureWindowsPath(name).suffix.lower() != ".mp4":
        raise HTTPException(415, "Only .mp4 files are supported.")
    if (upload.content_type or "").lower() != "video/mp4":
        raise HTTPException(415, "Use the video/mp4 content type.")

    source = upload.file
    chunk = source.read(CHUNK_SIZE)
    if not chunk:
        raise HTTPException(400, "The video file is empty.")
    # The initial box size precedes the four-byte file type marker.
    if chunk[4:8] != b"ftyp":
        raise HTTPException(400, "Invalid MP4 file signature.")

    limit = settings.max_video_size_mb * 1024 * 1024
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    video_id = uuid4()
    path = settings.upload_dir / f"{video_id}.mp4"
    size = 0
    # Only clean up a file that this request successfully created.
    destination = path.open("xb")
    try:
        with destination:
            while chunk:
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"Video exceeds {settings.max_video_size_mb} MB.")
                destination.write(chunk)
                chunk = source.read(CHUNK_SIZE)
        metadata = read_metadata(path, video_id, settings)
        return VideoUploadResponse(
            video_id=video_id,
            original_filename=name,
            file_size_bytes=size,
            content_type="video/mp4",
            metadata=metadata.model_dump(exclude={"video_id", "file_size_bytes"}),
        )
    except Exception:
        path.unlink(missing_ok=True)
        raise
