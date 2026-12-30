from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, PositiveInt, model_validator

Hand = Literal["left", "right"]
PhaseName = Literal[
    "preparation", "backswing", "forward_swing", "estimated_contact",
    "follow_through", "recovery", "unclassified",
]
Status = Literal["detected", "partial", "insufficient_data", "no_swing_detected", "ambiguous"]
Score = Annotated[FiniteFloat, Field(ge=0, le=1)]


class PhaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    handedness: Hand


class PhaseRules(BaseModel):
    smoothing_ms: PositiveInt = 65
    max_gap_ms: PositiveInt = 150
    min_speed: float = Field(1.8, gt=0, allow_inf_nan=False)
    min_amplitude: float = Field(0.65, gt=0, allow_inf_nan=False)
    min_sustain_ms: PositiveInt = 75
    stable_ms: PositiveInt = 120
    competition_ratio: float = Field(0.78, gt=0, le=1)


class VideoInfo(BaseModel):
    width: PositiveInt
    height: PositiveInt
    fps: FiniteFloat
    total_frames: PositiveInt
    duration_seconds: FiniteFloat
    frame_step: PositiveInt
    frames_processed: PositiveInt


class Boundary(BaseModel):
    frame_index: int
    timestamp_ms: int


class Interval(BaseModel):
    name: PhaseName
    start: Boundary
    end: Boundary
    duration_ms: int
    reliability: Score
    reason: str


class KeyFrame(Boundary):
    reliability: Score
    reason: str
    measurements: dict[str, FiniteFloat | None]


class KeyFrames(BaseModel):
    preparation_reference: KeyFrame | None = None
    backswing_start: KeyFrame | None = None
    maximum_backswing: KeyFrame | None = None
    forward_swing_start: KeyFrame | None = None
    peak_wrist_speed: KeyFrame | None = None
    estimated_contact: KeyFrame | None = None
    follow_through_end: KeyFrame | None = None
    recovery_reference: KeyFrame | None = None


class PhaseWarning(BaseModel):
    code: str
    explanation: str


class CandidateEvidence(BaseModel):
    peak: Boundary
    peak_speed_torso_s: FiniteFloat
    amplitude_torso: FiniteFloat
    sustained_ms: int
    direction_consistency: FiniteFloat
    prominence: FiniteFloat
    supporting_signals: list[str]
    rank: FiniteFloat


class Outcome(BaseModel):
    status: Status
    reliability: Score
    signal_coverage_percent: FiniteFloat
    measurement_coverage_percent: FiniteFloat
    interpolated_frames: int
    torso_length_px: FiniteFloat | None
    speed_threshold_torso_s: FiniteFloat | None
    candidates: list[CandidateEvidence]
    phases: list[Interval]
    keyframes: KeyFrames
    contact_window: Interval | None
    warnings: list[PhaseWarning]


class PhaseResult(Outcome):
    schema_version: Literal[1]
    algorithm_version: str
    video_id: UUID
    handedness: Hand
    analyzed_at: datetime
    source_measurement: str
    source_pose: str
    video: VideoInfo
    rules: PhaseRules
    limitations: list[str]

    @model_validator(mode="after")
    def check_timeline(self):
        last = -1
        for phase in self.phases:
            if (phase.start.frame_index < last or phase.end.frame_index < phase.start.frame_index
                    or phase.end.frame_index >= self.video.total_frames
                    or phase.duration_ms != phase.end.timestamp_ms - phase.start.timestamp_ms
                    or phase.duration_ms < 0):
                raise ValueError("Invalid phase timeline")
            last = phase.end.frame_index
        return self


class KeyFrameResponse(BaseModel):
    video_id: UUID
    handedness: Hand
    status: Status
    reliability: Score
    keyframes: KeyFrames
    contact_window: Interval | None
    warnings: list[PhaseWarning]
