from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class VideoUploadResponse(BaseModel):
    video_id: UUID
    original_filename: str
    file_size_bytes: int
    content_type: str
    status: Literal["uploaded"] = "uploaded"
    message: str = "Video uploaded successfully"
