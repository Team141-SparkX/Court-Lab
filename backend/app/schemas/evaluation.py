from datetime import datetime
from typing import Literal, get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, PositiveInt, model_validator

from app.schemas.phase import Boundary, Hand, Interval, Score, VideoInfo

Phase = Literal["preparation", "backswing", "forward_swing", "estimated_contact",
                "follow_through", "recovery"]
RuleStatus = Literal["neutral_observation", "positive_observation", "potential_issue",
                     "insufficient_data", "not_applicable"]
Status = Literal["completed", "partial", "insufficient_data", "ambiguous", "no_swing_detected"]


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"example": {"handedness": "right"}})
    handedness: Hand | None = None


class Policy(BaseModel):
    min_coverage: Score = 0.6
    min_frames: int = Field(3, ge=3)
    min_duration_ms: PositiveInt = 80
    min_phase_reliability: Score = 0.35
    max_interpolation: Score = 0.2
    angle_tolerance: float = Field(3, ge=0, allow_inf_nan=False)


class Rule(BaseModel):
    rule_id: str
    rule_version: str = "1.0"
    name: str
    category: Literal["lower_body", "upper_body", "swing"]
    required_phases: list[Phase]
    required_measurements: list[str]
    metric: str
    unit: str
    description: str
    minimum_inputs: str
    interpretation: str
    evidence_type: Literal["descriptive_measurement", "engineering_heuristic"]
    reference_ids: list[str]
    limitations: str


class Registry(BaseModel):
    version: str
    policy: Policy
    references: dict[str, str]
    rules: list[Rule]


class Statistics(BaseModel):
    valid_count: int
    coverage: Score
    measurement_reliability: Score
    minimum: FiniteFloat
    maximum: FiniteFloat
    mean: FiniteFloat
    median: FiniteFloat
    p10: FiniteFloat
    p90: FiniteFloat
    range: FiniteFloat
    start: FiniteFloat
    end: FiniteFloat
    change: FiniteFloat
    trend_per_s: FiniteFloat | None
    first: Boundary
    last: Boundary
    duration_ms: int


class PhaseFeatures(BaseModel):
    interval: Interval
    statistics: dict[str, Statistics]
    warnings: list[str]


class Finding(BaseModel):
    rule_id: str
    rule_version: str
    category: str
    phases: list[Phase]
    metric: str
    status: RuleStatus
    observed_value: FiniteFloat | None
    unit: str
    details: dict[str, FiniteFloat] = Field(default_factory=dict)
    reliability: Score
    phase_reliability: Score
    measurement_reliability: Score
    valid_frame_count: int
    measurement_coverage: Score
    interpolation_fraction: Score
    supporting_frames: list[Boundary]
    observation: str
    evidence_type: str
    reference_ids: list[str]
    warnings: list[str]


class EvaluationSummary(BaseModel):
    video_id: UUID
    handedness: Hand
    status: Status
    created_at: datetime
    registered_rules: int
    evaluated_rules: int
    unavailable_rules: int
    counts: dict[RuleStatus, int]
    reliability_distribution: dict[str, int]
    warnings: list[str]


class Evaluation(EvaluationSummary):
    schema_version: Literal[1]
    algorithm_version: str
    registry_version: str
    phase_algorithm: str
    measurement_schema: int
    source_pose: str
    source_measurement: str
    source_phase: str
    configuration_id: str
    policy: Policy
    video: VideoInfo
    phase_summaries: dict[Phase, PhaseFeatures]
    results: list[Finding]
    limitations: list[str]

    @model_validator(mode="after")
    def check_counts(self):
        if len({r.rule_id for r in self.results}) != len(self.results):
            raise ValueError("Duplicate rule ID")
        usable = sum(r.status not in ("not_applicable", "insufficient_data") for r in self.results)
        if (len(self.results) != self.registered_rules or usable != self.evaluated_rules
                or self.unavailable_rules != len(self.results) - usable):
            raise ValueError("Invalid availability counts")
        expected = {key: 0 for key in ("low", "moderate", "high")}
        for finding in self.results:
            if finding.status not in ("not_applicable", "insufficient_data"):
                if finding.observed_value is None or not finding.supporting_frames:
                    raise ValueError("Missing observation evidence")
                expected[reliability_bin(finding.reliability)] += 1
            if finding.valid_frame_count != len(finding.supporting_frames):
                raise ValueError("Invalid supporting frame count")
        if expected != self.reliability_distribution:
            raise ValueError("Invalid distribution")
        if self.counts != {name: sum(r.status == name for r in self.results) for name in get_args(RuleStatus)}:
            raise ValueError("Invalid status counts")
        return self


def reliability_bin(value):
    return "low" if value < 0.4 else "moderate" if value < 0.7 else "high"


class PhaseEvaluation(BaseModel):
    video_id: UUID
    handedness: Hand
    phase: Phase
    summary: PhaseFeatures | None
    results: list[Finding]
