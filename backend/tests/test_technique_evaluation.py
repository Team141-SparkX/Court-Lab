from datetime import datetime, timezone

import numpy as np
import pytest

from app.computer_vision.technique_evaluation import lower_body, swing, upper_body
from app.computer_vision.technique_evaluation.evaluator import evaluate
from app.computer_vision.technique_evaluation.features import build_context, robust_series, statistics
from app.computer_vision.technique_evaluation.reliability import Unavailable
from app.computer_vision.technique_evaluation.rules import BACK, CONTACT, FOLLOW, FORWARD, PRE, RULES
from app.schemas.evaluation import Policy
from app.schemas.phase import Boundary, Interval, KeyFrame, KeyFrames, PhaseResult, PhaseRules, VideoInfo
from tests.phase_fixtures import clip


def independent(hand="right", **options):
    source, record = clip(hand=hand, **options)

    def point(i):
        row = record.frames[i]
        return Boundary(frame_index=row.frame_index, timestamp_ms=row.timestamp_ms)

    def interval(name, i, j):
        a, b = point(i), point(j)
        return Interval(name=name, start=a, end=b, duration_ms=b.timestamp_ms-a.timestamp_ms,
                        reason="fixture", reliability=0.83)

    def event(i):
        return KeyFrame(**point(i).model_dump(), reason="fixture", measurements={}, reliability=0.76)

    phase = PhaseResult(
        schema_version=1, algorithm_version="fixture", video_id=source.video_id,
        handedness=hand, analyzed_at=datetime.now(timezone.utc), source_measurement="test",
        source_pose="test", video=VideoInfo.model_validate(source, from_attributes=True),
        rules=PhaseRules(), limitations=[], status="detected", reliability=0.8,
        signal_coverage_percent=100, measurement_coverage_percent=100, interpolated_frames=0,
        torso_length_px=None, speed_threshold_torso_s=None, candidates=[], warnings=[],
        phases=[interval(PRE, 0, 14), interval(BACK, 15, 33), interval(FORWARD, 34, 50),
                interval(FOLLOW, 50, 65), interval("recovery", 66, 78)],
        contact_window=interval(CONTACT, 47, 53),
        keyframes=KeyFrames(estimated_contact=event(50), peak_wrist_speed=event(49),
                            maximum_backswing=event(33), follow_through_end=event(65)),
    )
    return source, record, phase, Policy()


@pytest.fixture
def ctx():
    return build_context(*independent())


def finding(module, ctx, code):
    return next(r for r in module.evaluate(ctx) if r.rule_id == code)


def test_irregular_statistics(ctx):
    ctx.times[:5] = [0, 10, 20, 80, 120]
    ctx.values["hip_tilt"][:5] = [1, 3, np.nan, 7, 9]
    stats = statistics(ctx, np.arange(5), "hip_tilt")
    assert (stats.median, stats.mean, stats.range, stats.coverage) == (5, 5, 8, 0.8)
    assert stats.change == 6
    assert stats.trend_per_s == pytest.approx(6000 / 95)
    assert np.isnan(robust_series([1, 1, 100, 1, 1])[2])


@pytest.mark.parametrize("change,word", [(20, "increased"), (-15, "decreased"), (1, "little")])
def test_loading(ctx, change, word):
    v = ctx.values["bilateral_flexion"]
    v[:] = 25
    v[ctx.rows[BACK]] += change
    assert finding(lower_body, ctx, "LB01").observed_value == 25
    assert word in finding(lower_body, ctx, "LB02").observation
    assert finding(lower_body, ctx, "LB03").observed_value == -change


def test_knee_difference_and_stance(ctx):
    ctx.values["knee_difference"][:] = -13
    ctx.values["stance_width_normalised"][:] = np.arange(len(ctx.times)) / 50
    assert finding(lower_body, ctx, "LB06").observed_value == -13
    assert finding(lower_body, ctx, "LB04").details["backswing_change"] > 0
    ctx.values["left_ankle_x"][:] = np.nan
    assert finding(lower_body, ctx, "LB05").observed_value is None


@pytest.mark.parametrize("end,word", [(175, "extended"), (85, "flexed"), (111, "little")])
def test_elbow(ctx, end, word):
    ids = ctx.rows[FORWARD]
    ctx.values["playing_elbow_angle"][ids] = np.linspace(110, end, len(ids))
    assert word in finding(upper_body, ctx, "UB02").observation
    assert "at_reversal" in finding(upper_body, ctx, "UB01").details


def test_complete_contact_window(ctx):
    ctx.values["playing_elbow_angle"][47:54] = [90, 100, 110, 160, 110, 120, 130]
    r = finding(upper_body, ctx, "UB03")
    assert (r.observed_value, r.details["range"], r.valid_frame_count) == (110, 70, 7)
    assert r.reliability <= 0.76
    ctx.values["playing_elbow_angle"][47:51] = np.nan
    assert "low_coverage" in finding(upper_body, ctx, "UB03").warnings


@pytest.mark.parametrize("metric,code", [("torso_inclination", "UB04"), ("shoulder_tilt", "UB05"),
                                         ("hip_tilt", "UB06")])
def test_projected_orientation(ctx, metric, code):
    ctx.values[metric][:] = np.linspace(-20, 10, len(ctx.times))
    assert finding(upper_body, ctx, code).details["backswing_change"] > 0


@pytest.mark.parametrize("hand,mirror,width,height,fps,step", [
    ("right", 1, 800, 600, 30, 1), ("left", -1, 1600, 1200, 60, 2),
    ("right", -1, 720, 1280, 30, 1), ("left", 1, 1920, 1080, 60, 1),
])
def test_normalisation(hand, mirror, width, height, fps, step):
    c = build_context(*independent(hand, mirror=mirror, width=width, height=height, fps=fps,
                                   step=step, motion=lambda ms: ms / 2000))
    r = finding(swing, c, "SW02")
    assert r.observed_value == pytest.approx(11 * step / fps / 2, abs=0.012)
    assert r.supporting_frames[0].frame_index == 34 * step
    assert r.details["progression_ratio"] == pytest.approx(1)


@pytest.mark.parametrize("slope", [4, -4])
def test_speed(ctx, slope):
    ctx.values["relative_speed"][:] = 14 + slope * ctx.times / 1000
    assert finding(swing, ctx, "SW03").observed_value * slope > 0
    assert finding(swing, ctx, "SW04").observed_value == pytest.approx(slope)
    assert finding(swing, ctx, "SW07").observed_value * slope > 0


def test_noisy_speed(ctx):
    ctx.values["relative_speed"][:] = 2
    ctx.values["relative_speed"][44] = 100
    assert "peak_frame" not in finding(swing, ctx, "SW03").details
    assert finding(swing, ctx, "SW04").observed_value is None
    with pytest.raises(Unavailable):
        swing.robust_slope(np.arange(8) * 80, np.arange(8))


def test_interior_interval_and_gap(ctx):
    speed = ctx.values["relative_speed"]
    speed[:] = 5
    speed[38:45] = 0
    assert finding(swing, ctx, "SW08").observed_value == ctx.times[44] - ctx.times[38]
    speed[42] = np.nan
    assert "tracking_gap" in finding(swing, ctx, "SW08").warnings


def test_continuation(ctx):
    ctx.phase.keyframes.follow_through_end = None
    r = finding(swing, ctx, "SW06")
    assert r.supporting_frames[0].frame_index == 53 and r.observed_value > 0
    assert "truncated_follow_through" in r.warnings
    ctx.rows[FOLLOW] = np.arange(50, 55)
    assert finding(swing, ctx, "SW06").observed_value is None


def test_low_boundary(ctx):
    ctx.windows[FORWARD].reliability = 0.1
    assert finding(swing, ctx, "SW02").observed_value is None
    ctx.phase.keyframes.estimated_contact.reliability = 0.12
    for module, code in [(upper_body, "UB03"), (swing, "SW05"), (swing, "SW06")]:
        assert "low_phase_reliability" in finding(module, ctx, code).warnings


@pytest.mark.parametrize("status", ["insufficient_data", "ambiguous", "no_swing_detected"])
def test_no_findings(status):
    args = independent()
    args[2].status = status
    result = evaluate(*args)
    assert result["status"] == status
    assert all(r.observed_value is None and not r.supporting_frames for r in result["results"])


def test_partial():
    args = independent()
    args[2].phases = args[2].phases[1:-1]
    args[2].status = "partial"
    result = evaluate(*args)
    assert result["status"] == "partial"
    assert len(set(r.rule_id for r in RULES)) == len(result["results"]) == 20
    assert result["counts"]["not_applicable"] == 2
    assert not any(r.status in ("positive_observation", "potential_issue") for r in result["results"])


def test_alignment():
    args = independent()
    args[2].keyframes.estimated_contact.timestamp_ms += 1
    with pytest.raises(ValueError, match="Unmatched"):
        evaluate(*args)


def test_interpolation():
    c = build_context(*independent(missing=[36, 38, 40, 42]))
    assert "excess_interpolation" in finding(swing, c, "SW02").warnings


def test_alternating_tracking_noise():
    with pytest.raises(Unavailable, match="oscillating"):
        swing.robust_slope(np.arange(12) * 33, np.tile([1, 8], 6))


def test_weak_measurement_support():
    args = independent()
    for row in args[0].frames[34:51]:
        next(point for point in row.landmarks if point.landmark_id == 14).visibility = 0.64
    c = build_context(*args)
    assert c.summaries[FORWARD].statistics["playing_elbow_angle"].measurement_reliability == 0.64
    r = finding(upper_body, c, "UB02")
    assert r.reliability <= 0.64 and "weak_landmarks" in r.warnings
