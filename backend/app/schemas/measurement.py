from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, FiniteFloat, PositiveInt, model_validator

from app.schemas.pose import NAMES, PoseStats


# A missing point or a bad timestamp need not invalidate unrelated measurements.
class ImagePoint(BaseModel):
    landmark_id: int = Field(ge=0, le=32)
    name: str
    x: float | None = None
    y: float | None = None
    visibility: float | None = None
    presence: float | None = None


class SourceFrame(BaseModel):
    frame_index: int
    timestamp_ms: int
    pose_detected: bool
    landmarks: list[ImagePoint]


class MeasurementSource(PoseStats):
    schema_version: Literal[1]
    width: PositiveInt
    height: PositiveInt
    fps: FiniteFloat
    frames: list[SourceFrame]

    @model_validator(mode="after")
    def check_source(self):
        if self.fps <= 0 or self.duration_seconds <= 0 or len(self.frames) != self.frames_processed:
            raise ValueError("Invalid source metadata")
        detected = sum(frame.pose_detected for frame in self.frames)
        if (detected != self.frames_with_pose
                or self.frames_without_pose != self.frames_processed - detected
                or self.detection_rate != detected / self.frames_processed):
            raise ValueError("Invalid source counts")
        for i, frame in enumerate(self.frames):
            if frame.frame_index != i * self.frame_step or frame.frame_index >= self.total_frames:
                raise ValueError("Invalid frame ordering")
            ids = set()
            for point in frame.landmarks:
                if point.landmark_id in ids or point.name != NAMES[point.landmark_id]:
                    raise ValueError("Invalid landmark mapping")
                ids.add(point.landmark_id)
        return self


class ReliabilitySettings(BaseModel):
    min_visibility: FiniteFloat
    min_separation_pixels: FiniteFloat
    max_wrist_gap_ms: PositiveInt


class FrameQuality(BaseModel):
    available_metrics: int
    unavailable_metrics: dict[str, str]
    landmark_issues: dict[str, str]
    warnings: list[str]


class MeasurementFrame(BaseModel):
    frame_index: int
    timestamp_ms: int
    pose_detected: bool
    measurements: dict[str, FiniteFloat | None]
    quality: FrameQuality


class MetricStats(BaseModel):
    valid_frames: int
    unavailable_frames: int
    coverage_percent: FiniteFloat
    minimum: FiniteFloat | None = None
    maximum: FiniteFloat | None = None
    mean: FiniteFloat | None = None
    median: FiniteFloat | None = None
    range: FiniteFloat | None = None
    min_frame_index: int | None = None
    max_frame_index: int | None = None
    aggregates_withheld: str | None = None


class MeasurementSummary(BaseModel):
    video_id: UUID
    status: Literal["completed", "no_pose_detected", "insufficient_data"]
    total_frames: PositiveInt
    frames_processed: PositiveInt
    frames_with_pose: int
    coverage_percent: FiniteFloat
    reliability: ReliabilitySettings
    units: dict[str, str]
    statistics: dict[str, MetricStats]
    warning_frame_counts: dict[str, int]


class MeasurementRecord(BaseModel):
    schema_version: Literal[1]
    source_fingerprint: str
    summary: MeasurementSummary
    frames: list[MeasurementFrame]

    @model_validator(mode="after")
    def check_frames(self):
        if len(self.frames) != self.summary.frames_processed:
            raise ValueError("Inconsistent frame count")
        previous = -1
        for frame in self.frames:
            if frame.frame_index <= previous or frame.measurements.keys() != self.summary.units.keys():
                raise ValueError("Invalid measurement frame")
            previous = frame.frame_index
        return self


class MeasurementPage(BaseModel):
    video_id: UUID
    total_processed_frames: int
    offset: int
    limit: int
    frames: list[MeasurementFrame]
