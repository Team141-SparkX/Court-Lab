from math import isfinite
from types import SimpleNamespace

import pytest

from app.computer_vision.technique_scoring.aggregation import aggregate, mean
from app.computer_vision.technique_scoring.metric_scoring import Unsupported, compare, robust_statistics
from app.computer_vision.technique_scoring.registry import CATEGORIES, RULES
from app.computer_vision.technique_scoring.scorer import score
from app.schemas.reference_profile import Distribution, ReferenceProfile
from app.schemas.scoring import Policy
from tests.scoring_fixtures import REQUEST, synthetic


def distribution(**changes):
    return Distribution(**(synthetic().metrics[1].model_dump() | changes))


def test_robust_summary():
    assert robust_statistics([10, 3, 8, 6, 100]) == (8, 6, 10, 2)


def test_median_and_iqr():
    ref = distribution(mad=None, q1=-0.6745, q3=0.6745)
    assert compare(0, ref)["similarity"] == 100
    assert compare(1, ref)["similarity"] == pytest.approx(60.653065971263345, abs=1e-12)
    assert compare(-1, ref)["similarity"] == compare(1, ref)["similarity"]
    assert compare(2, ref)["similarity"] == pytest.approx(13.53352832366127)
    assert compare(1, distribution())["scale"] == pytest.approx(14.826)


@pytest.mark.parametrize("x,expected", [(0, 100), (5, 100), (-2, 100), (6, 60.65306597), (-3, 60.65306597)])
def test_interval(x, expected):
    ref = distribution(method="interval", lower=-2, upper=5, mad=None, q1=0, q3=1.349)
    result = compare(x, ref)
    assert result["similarity"] == pytest.approx(expected)
    assert result["difference"] == x


@pytest.mark.parametrize("values", [{"mad": 0}, {"mad": 1e-280}, {"mad": None, "q1": 0, "q3": 0}])
def test_unresolved(values):
    with pytest.raises(Unsupported, match="dispersion"):
        compare(0, distribution(**values))


@pytest.mark.parametrize("x", [0, 1e-300, -1e308, 1e308, 1e10])
def test_bounds(x):
    result = compare(x, distribution())
    assert all(map(isfinite, result.values()))
    assert 0 <= result["similarity"] <= 100


def test_overflow():
    with pytest.raises(Unsupported):
        compare(1e308, distribution(median=-1e308, q1=-1e308))


@pytest.mark.parametrize("changes", [
    {"mad": -1}, {"q1": 2}, {"q3": -2}, {"median": float("nan")},
    {"reliability": 1.1}, {"q3": float("inf")}, {"unit": "radians"},
    {"lower": -2}, {"lower": 1, "upper": 0}, {"method": "interval"},
    {"resolution": 0}, {"weight": -1}, {"weight": 0}, {"metric": "different"},
    {"method": "circular"}, {"sample_count": 0},
])
def test_invalid_distribution(changes):
    with pytest.raises(ValueError):
        distribution(**changes)


def test_duplicate_metric():
    profile = synthetic()
    profile.metrics.append(profile.metrics[0])
    with pytest.raises(ValueError):
        ReferenceProfile.model_validate(profile.model_dump())


@pytest.mark.parametrize("weights", [{}, {"LOWER_BODY": 0}, {k: 1 for k in Policy().weights}])
def test_bad_policy(weights):
    with pytest.raises(ValueError):
        Policy(weights=weights)


def test_means():
    assert mean([(10, 1), (90, 1)]) == 50
    assert mean([(10, 1), (90, 3)]) == 70


def test_category_coverage_and_reliability():
    p = Policy()
    expected = {k: {} for k in p.weights}
    expected["LOWER_BODY"] = {"LB01": 1, "LB03": 1}
    rows = [SimpleNamespace(category="LOWER_BODY", rule_id=code, similarity=value,
                            effective_weight=weight, reliability=weight)
            for code, value, weight in [("LB01", 100, 0.8), ("LB03", 40, 0.4)]]
    categories, cov, overall, _ = aggregate(p, expected, rows)
    assert cov == 0.2 and overall is None
    assert categories[0].similarity == pytest.approx(80)
    assert categories[0].reliability == pytest.approx(0.6)
    categories, cov, overall, _ = aggregate(p, expected, rows[:1])
    assert cov == 0.1 and overall is None
    assert categories[0].similarity == 100 and categories[1].similarity is None
    p.category_coverage = 0.8
    assert aggregate(p, expected, rows[:1])[0][0].similarity is None


@pytest.fixture
def evaluation():
    rows = [SimpleNamespace(rule_id=m.rule_id, status="neutral_observation", reliability=0.8,
                            phase_reliability=0.9, measurement_reliability=0.95,
                            measurement_coverage=1, interpolation_fraction=0, warnings=[], observed_value=m.median,
                            phases=m.phases, metric=m.metric, unit=m.unit, rule_version="1.0",
                            supporting_frames=[{"frame_index": 3, "timestamp_ms": 100}])
            for m in synthetic().metrics]
    return SimpleNamespace(status="completed", results=rows, handedness="right",
                           algorithm_version="projected-motion-v1", phase_algorithm="forehand-2d-v1",
                           registry_version="1.0", measurement_schema=1)


def run(ev, ref=None, request=REQUEST):
    return score(ev, ref or synthetic(), request, Policy())


def test_complete(evaluation):
    result = run(evaluation)
    assert len(RULES) == 20 and len(CATEGORIES) == 8
    assert result["status"] == "completed"
    assert result["overall_similarity"] == 100 and result["weighted_coverage"] == 1
    assert result["overall_reliability"] == 0.8
    assert any(e.reason == "circular_contact_proxy" for e in result["excluded_metrics"])


@pytest.mark.parametrize("key,value", [("camera", "rear"), ("handedness", "left"),
                                        ("normalisation", "pixels"), ("rule_registry", "future"),
                                        ("measurement_algorithm", "other"), ("style", "flat")])
def test_incompatibility(evaluation, key, value):
    result = run(evaluation, synthetic().model_copy(update={key: value}))
    assert result["status"] == "incompatible_reference"
    assert not result["metric_results"] and result["overall_similarity"] is None


@pytest.mark.parametrize("status", ["ambiguous", "no_swing_detected", "insufficient_data"])
def test_non_swing(evaluation, status):
    evaluation.status = status
    result = run(evaluation)
    assert result["status"] == status and result["overall_similarity"] is None


def test_missing_conditions(evaluation):
    result = run(evaluation, request=REQUEST.model_copy(update={"camera": None}))
    assert result["warnings"][0].code == "unknown_camera"


def test_definition_and_support(evaluation):
    ref = synthetic()
    ref.metrics[0].rule_version = "2"
    ref.metrics[1].sample_count = 2
    ref.metrics[2].reliability = 0.1
    evaluation.results[3].reliability = 0.2
    result = run(evaluation, ref)
    reasons = {r.reason for r in result["excluded_metrics"]}
    assert {"incompatible_definition", "insufficient_reference_samples",
            "low_reference_reliability", "low_measurement_reliability"} <= reasons
    assert result["weighted_coverage"] == pytest.approx(0.55)
    assert result["overall_similarity"] is None and len(result["metric_results"]) == 4


def test_partial(evaluation):
    evaluation.status = "partial"
    evaluation.results.pop()
    result = run(evaluation)
    assert result["status"] == "partial"
    assert result["overall_similarity"] == 100 and result["weighted_coverage"] == 0.8


def test_zero_eligible(evaluation):
    result = run(evaluation, synthetic().model_copy(update={"player_count": 1}))
    assert result["status"] == "insufficient_data"
    assert not result["metric_results"] and result["overall_similarity"] is None


def test_excess_interpolation(evaluation):
    evaluation.results[-1].interpolation_fraction = 0.3
    result = run(evaluation)
    assert any(item.reason == "excess_interpolation" for item in result["excluded_metrics"])


def test_profile_weight_before_renormalisation(evaluation):
    ref = synthetic()
    ref.metrics[0].weight = 0.5
    evaluation.results[0].reliability = 0.1
    result = run(evaluation, ref)
    assert result["categories"][0].coverage == pytest.approx(2/3)
    assert result["weighted_coverage"] == pytest.approx(14/15)
    assert result["overall_similarity"] == 100


def test_sparse_reference_does_not_unlock_overall(evaluation):
    ref = synthetic()
    ref.metrics = ref.metrics[:1]
    ref.supported_rule_ids = ["LB01"]
    result = run(evaluation, ref)
    assert result["overall_similarity"] is None and result["weighted_coverage"] == 0.2
    assert result["categories"][0].similarity == 100


def test_personal_baseline(evaluation):
    ref = synthetic().model_copy(update={"source_type": "personal_baseline", "player_count": 1})
    assert run(evaluation, ref)["overall_similarity"] == 100
