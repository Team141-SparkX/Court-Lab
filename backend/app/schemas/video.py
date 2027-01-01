from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class VideoMetadata(BaseModel):
    width: int
    height: int
    fps: float
    frame_count: int
    duration_seconds: float
    is_decodable: bool


class VideoMetadataResponse(VideoMetadata):
    video_id: UUID
    file_size_bytes: int


class VideoUploadResponse(BaseModel):
    video_id: UUID
    original_filename: str
    file_size_bytes: int
    content_type: str
    status: Literal["uploaded"] = "uploaded"
    message: str = "Video uploaded successfully"
    metadata: VideoMetadata
