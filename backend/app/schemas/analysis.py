from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, FiniteFloat

from app.schemas.evaluation import Evaluation, Phase
from app.schemas.measurement import MeasurementSummary
from app.schemas.phase import Boundary, Hand, Interval, KeyFrames, Score
from app.schemas.video import VideoMetadata


class Progress(BaseModel):
    video_id: UUID
    handedness: Hand | None = None
    status: Literal["uploaded","queued","processing","completed","partial","failed","insufficient_data"]
    progress: int = Field(ge=0, le=100)
    current_stage: str
    message: str


class Playback(VideoMetadata):
    original_url: str
    overlay_url: str | None


class Coverage(BaseModel):
    analysed_frames: int
    detected_frames: int
    coverage: Score


class CoachingCue(BaseModel):
    classification: Literal["strength", "improvement", "observation"]
    title: str
    noticed: str
    why: str
    action: str
    limitation: str
    drill_id: str
    priority: int


class Observation(BaseModel):
    cue: CoachingCue | None = None
    id: str
    category: str
    title: str
    observation: str
    explanation: str
    phases: list[Phase]
    start: Boundary
    end: Boundary
    reliability: Score
    metric: str
    value: FiniteFloat
    unit: str
    warnings: list[str]


class Practice(BaseModel):
    id: str
    name: str
    purpose: str
    steps: list[str]
    category: str
    rules: list[str]


class Highlights(BaseModel):
    primary_observations: list[Observation]
    practice_suggestions: list[Practice]
    recording_improvements: list[str]


class Feedback(Highlights):
    observations: list[Observation]
    withheld: dict[str, list[str]]


class ModelStatus(BaseModel):
    status: Literal["disabled","model_unavailable","available"]
    model_id: str | None = None
    experimental: Literal[True] = True


class Prediction(BaseModel):
    status: Literal["disabled","model_unavailable","insufficient_data","incompatible_input",
                    "beginner_pattern","expert_pattern"]
    experimental: Literal[True] = True
    model_id: str | None = None
    message: str
    warnings: list[str] = Field(default_factory=list)


class Similarity(BaseModel):
    status: str = "reference_required"
    overall_similarity: FiniteFloat | None = None


class Dashboard(BaseModel):
    video_id: UUID
    handedness: Hand
    status: Literal["completed","partial","insufficient_data"]
    video: Playback
    pose: Coverage
    phases: list[Interval]
    contact_window: Interval | None
    feedback: Highlights
    classification: Prediction
    scoring: Similarity
    warnings: list[str]
    limitations: list[str]


class Results(Dashboard):
    feedback: Feedback
    keyframes: KeyFrames
    measurements: MeasurementSummary
    evaluation: Evaluation
    created_at: datetime
    stage_seconds: dict[str, FiniteFloat]


class Snapshot(BaseModel):
    version: Literal[1] = 1
    inputs: dict[str,str]
    result: Results
