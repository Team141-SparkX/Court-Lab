from typing import Literal
from uuid import UUID

from mediapipe.tasks.python.vision.pose_landmarker import PoseLandmark
from pydantic import BaseModel, FiniteFloat, PositiveInt, model_validator

NAMES = tuple(PoseLandmark(i).name.lower() for i in range(33))


class Landmark(BaseModel):
    landmark_id: int
    name: str
    x: FiniteFloat
    y: FiniteFloat
    z: FiniteFloat
    visibility: FiniteFloat | None
    presence: FiniteFloat | None = None


class PoseFrame(BaseModel):
    frame_index: int
    timestamp_ms: int
    pose_detected: bool
    landmarks: list[Landmark]

    @model_validator(mode="after")
    def validate_points(self):
        if len(self.landmarks) != (33 if self.pose_detected else 0):
            raise ValueError("Incomplete pose")
        for i, point in enumerate(self.landmarks):
            if point.landmark_id != i or point.name != NAMES[i]:
                raise ValueError("Invalid landmark mapping")
        return self


class PoseStats(BaseModel):
    video_id: UUID
    total_frames: PositiveInt
    duration_seconds: FiniteFloat
    sampling_mode: Literal["automatic", "explicit"]
    frame_step: PositiveInt
    effective_fps: FiniteFloat
    frames_processed: PositiveInt
    frames_with_pose: int
    frames_without_pose: int
    detection_rate: FiniteFloat


class PoseSummary(PoseStats):
    status: Literal["completed", "no_pose_detected"]
    landmark_count: int
    first_pose: PoseFrame | None
    message: str


class StoredPose(PoseStats):
    schema_version: Literal[1]
    width: PositiveInt
    height: PositiveInt
    fps: FiniteFloat
    target_fps: PositiveInt | None
    model: str
    frames: list[PoseFrame]

    @model_validator(mode="after")
    def validate_frames(self):
        previous = -1
        detected = 0
        for i, frame in enumerate(self.frames):
            if frame.frame_index != i * self.frame_step or frame.timestamp_ms <= previous:
                raise ValueError("Invalid frame sequence")
            previous = frame.timestamp_ms
            detected += frame.pose_detected
        if (
            len(self.frames) != self.frames_processed
            or detected != self.frames_with_pose
            or self.frames_without_pose != self.frames_processed - detected
            or self.detection_rate != detected / self.frames_processed
        ):
            raise ValueError("Inconsistent pose statistics")
        return self


class PosePage(BaseModel):
    video_id: UUID
    total_processed_frames: int
    offset: int
    limit: int
    frames: list[PoseFrame]
