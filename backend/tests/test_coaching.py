from types import SimpleNamespace

import pytest

from app.computer_vision.technique_evaluation import swing
from app.computer_vision.technique_evaluation.features import build_context, statistics
from app.schemas.analysis import Feedback
from app.services.feedback_service import build
from tests.test_technique_evaluation import independent


def review(hand="right", slow=0):
    ctx = build_context(*independent(hand))
    ids = ctx.rows["forward_swing"]
    ctx.values["relative_speed"][ids] = 4
    ctx.values["relative_speed"][ids[3:3 + slow]] = .1
    forward = ctx.summaries["forward_swing"]
    forward.statistics["relative_speed"] = statistics(ctx, ids, "relative_speed")
    return SimpleNamespace(status="partial", policy=ctx.policy, warnings=[],
                           phase_summaries={"forward_swing": forward},
                           results=[r for r in swing.evaluate(ctx) if r.rule_id in ("SW02", "SW08")])


@pytest.mark.parametrize("hand", ["left", "right"])
@pytest.mark.parametrize("slow,kind", [(0, "strength"), (6, "improvement"), (1, "observation")])
def test_partial_rhythm(hand, slow, kind):
    ev = review(hand, slow)
    feedback = build(ev)
    card, = feedback.primary_observations
    assert card.cue.classification == kind
    assert card.cue.priority == 1
    assert card.cue.drill_id == feedback.practice_suggestions[0].id
    assert card.cue.drill_id == ("shadow" if slow == 1 else "rhythm")
    assert card.start.timestamp_ms < card.end.timestamp_ms
    assert len(feedback.recording_improvements) == 2
    assert all(c.id != "LB01" for c in feedback.observations)
    legacy = feedback.model_dump()
    for key in ("observations", "primary_observations"):
        for item in legacy[key]:
            item.pop("cue")
    assert Feedback.model_validate(legacy).primary_observations[0].cue is None


@pytest.mark.parametrize("warning", ["weak_landmarks", "projection_caution", "time_gap",
                                    "variable_signal", "missing_observations"])
def test_uncertain_evidence_never_corrects(warning):
    ev = review(slow=6)
    for r in ev.results:
        r.warnings.append(warning)
    assert not build(ev).practice_suggestions


@pytest.mark.parametrize("value", [None, float("nan"), float("inf")])
def test_invalid_and_missing(value):
    ev = review()
    for r in ev.results:
        r.observed_value = value
    assert not build(ev).observations
    ev.results.clear()
    assert build(ev).recording_improvements


def test_truncated_sweep_keeps_measurements_without_prescribing_a_drill():
    ev = review()
    ev.warnings = ["forward_swing_truncated"]
    feedback = build(ev)
    assert feedback.observations
    assert not feedback.practice_suggestions
    assert "mid-swing" in feedback.recording_improvements[0]


def test_no_conflicting_fallback_or_duplicate_drill():
    ev = review(slow=6)
    ev.warnings.append("abrupt_speed_peak")
    assert [c.id for c in build(ev).primary_observations] == ["SW02"]
    ev.status = "insufficient_data"
    assert not build(ev).practice_suggestions
