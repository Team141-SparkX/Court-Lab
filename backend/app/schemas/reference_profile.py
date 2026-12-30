from typing import Annotated, Literal

from pydantic import (AwareDatetime, BaseModel, ConfigDict, Field, FiniteFloat,
                      PositiveInt, StringConstraints, model_validator)

from app.computer_vision.technique_evaluation.rules import BY_ID
from app.schemas.evaluation import Phase
from app.schemas.phase import Hand, Score

ProfileID = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Camera = Literal["side", "front", "rear", "oblique"]
Condition = Literal["fixed_full_body", "fixed_upper_body"]
Style = Literal["flat", "topspin"]
Method = Literal["median", "interval"]
Weight = Annotated[FiniteFloat, Field(gt=0, le=1)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Distribution(Strict):
    rule_id: str
    rule_version: Text
    metric: Text
    phases: list[Phase] = Field(min_length=1)
    unit: Text
    median: FiniteFloat
    q1: FiniteFloat
    q3: FiniteFloat
    mad: FiniteFloat | None = Field(None, ge=0)
    lower: FiniteFloat | None = None
    upper: FiniteFloat | None = None
    resolution: FiniteFloat = Field(gt=0)
    sample_count: PositiveInt
    reliability: Score
    method: Method
    weight: Annotated[FiniteFloat, Field(ge=0.5, le=1)]
    provenance: Text

    @model_validator(mode="after")
    def check(self):
        rule = BY_ID.get(self.rule_id)
        if not rule or rule.unit != self.unit or rule.metric != self.metric:
            raise ValueError("Unknown metric or unit mismatch")
        if len(set(self.phases)) != len(self.phases):
            raise ValueError("Duplicate phase")
        if not self.q1 <= self.median <= self.q3:
            raise ValueError("Inconsistent quartiles")
        if (self.lower is None) != (self.upper is None):
            raise ValueError("Incomplete interval")
        if self.lower is not None and not (self.lower < self.upper and self.lower <= self.median <= self.upper):
            raise ValueError("Invalid reference interval")
        if self.method == "interval" and self.lower is None:
            raise ValueError("Interval required")
        return self


class PublicProfile(Strict):
    profile_id: ProfileID
    profile_version: Annotated[str, StringConstraints(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]
    schema_version: Literal[1]
    stroke: Literal["forehand"]
    handedness: Hand
    camera: Camera
    conditions: Condition
    style: Style | None = None
    source_type: Literal["synthetic_test", "personal_baseline", "research_dataset", "coach_reviewed"]
    recording_count: PositiveInt
    player_count: PositiveInt
    coach_reviewed: bool
    validation: Literal["experimental", "reviewed", "validated"]
    supported_rule_ids: list[str] = Field(min_length=1)


class ReferenceProfile(PublicProfile):
    name: Text
    created_at: AwareDatetime
    description: Text
    provenance: Text
    limitations: list[Text] = Field(min_length=1)
    evaluation_algorithm: Text
    phase_algorithm: Text
    measurement_algorithm: Text
    rule_registry: Text
    normalisation: Text
    metrics: list[Distribution] = Field(min_length=1)

    @model_validator(mode="after")
    def check(self):
        ids = {m.rule_id for m in self.metrics}
        if len(ids) != len(self.metrics) or sorted(ids) != sorted(self.supported_rule_ids):
            raise ValueError("Inconsistent or duplicate rule IDs")
        if self.player_count > self.recording_count or any(
                m.sample_count > self.recording_count for m in self.metrics):
            raise ValueError("Inconsistent reference support")
        if self.source_type == "coach_reviewed" and not self.coach_reviewed:
            raise ValueError("Coach review missing")
        return self

    def public(self):
        return PublicProfile(**self.model_dump(include=set(PublicProfile.model_fields)))
