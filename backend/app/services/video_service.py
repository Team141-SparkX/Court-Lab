from pathlib import PureWindowsPath
from uuid import uuid4

from fastapi import HTTPException, UploadFile

from app.core.config import Settings
from app.schemas.video import VideoUploadResponse

CHUNK_SIZE = 64 * 1024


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
    except Exception:
        path.unlink(missing_ok=True)
        raise

    return VideoUploadResponse(
        video_id=video_id,
        original_filename=name,
        file_size_bytes=size,
        content_type="video/mp4",
    )
