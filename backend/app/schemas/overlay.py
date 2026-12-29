from typing import Literal
from uuid import UUID

from pydantic import BaseModel, FiniteFloat


class OverlaySummary(BaseModel):
    video_id: UUID
    status: Literal["completed"] = "completed"
    width: int
    height: int
    fps: FiniteFloat
    total_frames: int
    frames_with_overlay: int
    frames_without_overlay: int
    interpolated_frames: int
    duration_seconds: FiniteFloat
    codec: Literal["h264"] = "h264"
    overlay_url: str
    message: str = "Skeleton overlay generated successfully"
