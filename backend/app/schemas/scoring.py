from datetime import datetime
from typing import Literal, get_args
from uuid import UUID

from pydantic import ConfigDict, Field, FiniteFloat, PositiveInt, model_validator

from app.schemas.phase import Boundary, Hand, Score
from app.schemas.reference_profile import Camera, Condition, Method, ProfileID, Strict, Style, Weight

Category = Literal["LOWER_BODY", "UPPER_BODY", "SWING_PROGRESSION", "FOLLOW_THROUGH", "MOVEMENT_STABILITY"]
Status = Literal["completed", "partial", "insufficient_data", "reference_required",
                 "incompatible_reference", "ambiguous", "no_swing_detected", "unsupported_analysis"]
DEFAULTS = dict(zip(get_args(Category), (0.20, 0.20, 0.25, 0.20, 0.15)))


class Policy(Strict):
    weights: dict[Category, Weight] = Field(default_factory=lambda: DEFAULTS.copy())
    max_interpolation: Score = 0.2
    min_samples: PositiveInt = 5
    min_players: PositiveInt = 2
    min_category_metrics: PositiveInt = 1
    min_categories: int = Field(3, ge=2, le=5)
    min_metrics: int = Field(4, ge=2)
    category_coverage: Weight = 0.5
    overall_coverage: Weight = 0.6

    @model_validator(mode="after")
    def check_weights(self):
        if set(self.weights) != set(DEFAULTS) or abs(sum(self.weights.values()) - 1) > 1e-12:
            raise ValueError("Five category weights must sum to one")
        return self


class ScoreRequest(Strict):
    model_config = ConfigDict(json_schema_extra={"example": {"reference_profile_id": "profile-id",
                              "handedness": "right", "camera": "side", "conditions": "fixed_full_body"}})
    reference_profile_id: ProfileID | None = None
    handedness: Hand | None = None
    camera: Camera | None = None
    conditions: Condition | None = None
    style: Style | None = None


class Rule(Strict):
    rule_id: str
    metric: str
    unit: str
    category: Category | None
    weight: Score
    rule_version: str
    strategies: list[Method]
    min_reliability: Score
    required_metadata: list[str]
    eligible: bool
    exclusion: str | None
    limitations: str


class Registry(Strict):
    version: str
    normalisation: str
    measurement_algorithm: str
    policy: Policy
    rules: list[Rule]


class WarningItem(Strict):
    code: str
    message: str


class Exclusion(Strict):
    rule_id: str
    reason: str


class Comparison(Strict):
    rule_id: str
    metric: str
    category: Category
    unit: str
    player_value: FiniteFloat
    reference_median: FiniteFloat
    lower: FiniteFloat | None
    upper: FiniteFloat | None
    difference: FiniteFloat
    distance: FiniteFloat
    scale: FiniteFloat
    similarity: FiniteFloat = Field(ge=0, le=100)
    reliability: Score
    effective_weight: Weight
    method: Method
    supporting_frames: list[Boundary]
    limitations: str


class CategoryResult(Strict):
    category: Category
    similarity: FiniteFloat | None = Field(ge=0, le=100)
    reliability: Score | None
    coverage: Score
    expected: int
    scored: int
    reason: str | None


class Summary(Strict):
    name: Literal["Reference Similarity Score"] = "Reference Similarity Score"
    video_id: UUID
    handedness: Hand
    created_at: datetime
    status: Status
    algorithm_version: str
    reference_profile_id: ProfileID | None
    reference_profile_version: str | None
    overall_similarity: FiniteFloat | None = Field(ge=0, le=100)
    overall_reliability: Score | None
    weighted_coverage: Score
    categories: list[CategoryResult]
    registered_metric_count: int
    reference_supported_metric_count: int
    eligible_metric_count: int
    scored_metric_count: int
    excluded_metric_count: int
    warnings: list[WarningItem]


class ScoreResult(Summary):
    schema_version: Literal[1] = 1
    registry_version: str
    source_measurement: str
    source_phase: str
    source_evaluation: str
    source_profile: str | None
    configuration_id: str
    request: ScoreRequest
    metric_results: list[Comparison]
    excluded_metrics: list[Exclusion]

    @model_validator(mode="after")
    def check_result(self):
        codes = [m.rule_id for m in [*self.metric_results, *self.excluded_metrics]]
        if (len(set(codes)) != len(codes) or len(codes) != self.registered_metric_count
                or len(self.metric_results) != self.scored_metric_count
                or self.eligible_metric_count != self.scored_metric_count
                or self.excluded_metric_count != len(self.excluded_metrics)
                or self.request.reference_profile_id != self.reference_profile_id
                or self.request.handedness not in (None, self.handedness)):
            raise ValueError("Inconsistent comparison metadata")
        if self.reference_profile_id is None and (
                self.status != "reference_required" or self.categories or self.metric_results
                or self.overall_similarity is not None or self.weighted_coverage):
            raise ValueError("Missing reference")
        if (self.overall_similarity is None) != (self.overall_reliability is None):
            raise ValueError("Invalid overall support")
        if self.overall_similarity is not None and not self.metric_results:
            raise ValueError("Missing comparison evidence")
        return self

    def summary(self):
        return Summary(**self.model_dump(include=set(Summary.model_fields)))
