import json
import math

import numpy as np
import pytest

from app.computer_vision.phase_detection import detect_phases
from app.computer_vision.phase_signals import prepare, smooth
from app.schemas.phase import PhaseRules
from tests.phase_fixtures import clip, trajectory


def analyze(**kwargs):
    return detect_phases(*clip(**kwargs), kwargs.get("hand", "right"), PhaseRules())


@pytest.mark.parametrize("hand", ["right", "left"])
@pytest.mark.parametrize("mirror", [1, -1])
@pytest.mark.parametrize("width,height", [(720, 1280), (1920, 1080), (400, 400)])
def test_sweep(hand, mirror, width, height):
    result = analyze(hand=hand, mirror=mirror, width=width, height=height)
    assert result.status == "detected"
    keys = result.keyframes
    assert 300 <= keys.backswing_start.timestamp_ms <= 500
    assert 950 <= keys.maximum_backswing.timestamp_ms <= 1150
    assert 1200 <= keys.estimated_contact.timestamp_ms <= 1350
    assert 1450 <= keys.follow_through_end.timestamp_ms <= 1650
    assert keys.recovery_reference.timestamp_ms >= 2200
    assert keys.peak_wrist_speed.measurements[f"{hand}_wrist_speed_px_s"] > 0
    assert result.contact_window.start.timestamp_ms <= 1275 <= result.contact_window.end.timestamp_ms
    assert keys.peak_wrist_speed.reason != keys.estimated_contact.reason
    assert result.contact_window.duration_ms > 0


@pytest.mark.parametrize("fps,step", [(10, 1), (24, 1), (60, 1), (30, 3), (60, 2), (120, 2)])
def test_sample_times(fps, step):
    src, record = clip(fps=fps, step=step)
    outcome = detect_phases(src, record, "right", PhaseRules())
    assert outcome.status == "detected"
    assert abs(outcome.keyframes.estimated_contact.timestamp_ms - 1275) < 100
    indices = {f.frame_index: f.timestamp_ms for f in src.frames}
    for point in outcome.keyframes.model_dump().values():
        assert indices[point["frame_index"]] == point["timestamp_ms"]
    assert [p.name for p in outcome.phases] == [
        "preparation", "backswing", "forward_swing", "follow_through", "recovery",
    ]
    for prev, nxt in zip(outcome.phases, outcome.phases[1:]):
        assert prev.end == nxt.start
        assert prev.duration_ms == prev.end.timestamp_ms - prev.start.timestamp_ms > 0


def test_irregular():
    times = [i + (12 if i % 2 else 0) for i in range(0, 2600, 33)]
    result = analyze(times=times, step=3)
    assert result.status == "detected"
    assert abs(result.keyframes.estimated_contact.timestamp_ms - 1275) < 100
    assert result.keyframes.estimated_contact.timestamp_ms in times


def test_smoothing_time_window():
    times = np.array([0, 20, 40, 300])
    values = np.array([[0, 0], [1, 0], [0, 0], [3, 1]])
    smoothed = smooth(times, values, 40)
    assert smoothed[1, 0] == pytest.approx(0.5)
    assert smoothed[-1].tolist() == [3, 1]
    assert values[1, 0] == 1


@pytest.mark.parametrize("motion", [
    lambda ms: 0, lambda ms: 0.012 * math.sin(ms),
    lambda ms: 1.5 if ms == 1000 else 0,
    lambda ms: trajectory(ms) * 0.1,
])
def test_no_swing(motion):
    result = analyze(motion=motion)
    assert result.status == "no_swing_detected"
    assert result.keyframes.estimated_contact is None
    assert [p.name for p in result.phases] == ["unclassified"]


def test_translation_only_and_wrong_arm():
    assert analyze(motion=lambda ms: 0, translation=2).status == "no_swing_detected"
    assert analyze(translation=1.5).status == "detected"
    assert detect_phases(*clip(), "left", PhaseRules()).status == "no_swing_detected"


@pytest.mark.parametrize("field", ["weak", "missing"])
def test_bounded_gap(field):
    source, record = clip(**{field: [38]})
    signal = prepare(source, record, "right", PhaseRules())
    assert not signal.observed[38]
    assert signal.interpolated == 1
    result = detect_phases(source, record, "right", PhaseRules())
    assert result.status == "detected"
    assert result.keyframes.estimated_contact.frame_index != 38
    assert result.reliability < analyze().reliability
    assert result.interpolated_frames == 1
    assert "short_gap" in [w.code for w in result.warnings]


def test_long_gap():
    source, record = clip(missing=range(35, 44))
    signal = prepare(source, record, "right", PhaseRules())
    assert signal.interpolated == 0
    assert len(signal.runs) == 2
    assert not signal.speed[35:44].any()
    result = detect_phases(source, record, "right", PhaseRules())
    assert result.status == "insufficient_data"
    assert result.keyframes.estimated_contact is None


def test_missing_measurement_and_unreliable_shoulder():
    source, record = clip()
    record.frames[1].measurements["right_wrist_x"] = None
    next(p for p in source.frames[2].landmarks if p.landmark_id == 12).visibility = 0.01
    signal = prepare(source, record, "right", PhaseRules())
    assert not signal.observed[1:3].any()


def test_truncated():
    result = analyze(times=list(range(1100, 2600, 33)))
    assert result.status == "partial"
    assert result.keyframes.maximum_backswing is None
    assert result.keyframes.backswing_start is None
    assert result.keyframes.preparation_reference is None
    assert result.keyframes.estimated_contact is not None
    result = analyze(times=list(range(0, 1570, 33)))
    assert result.status == "partial"
    assert result.keyframes.recovery_reference is None


def test_multiple_swings():
    result = analyze(times=list(range(0, 5300, 33)), motion=lambda t: trajectory(t % 2650))
    assert result.status == "ambiguous"
    assert len(result.candidates) >= 2
    assert result.keyframes.estimated_contact is None
    assert result.contact_window is None


@pytest.mark.parametrize("opts", [{"times": [0, 33, 66]}, {"missing": range(80)}, {"weak": range(80)}])
def test_too_little_data(opts):
    result = analyze(**opts)
    assert result.status == "insufficient_data"
    assert result.reliability == 0
    assert json.loads(result.model_dump_json(), parse_constant=pytest.fail)["candidates"] == []


def test_repeatable_and_configurable():
    src, record = clip()
    before = record.model_dump_json()
    first = detect_phases(src, record, "right", PhaseRules())
    assert 0 < first.reliability <= 1
    assert first == detect_phases(src, record, "right", PhaseRules())
    assert record.model_dump_json() == before
    strict = detect_phases(src, record, "right", PhaseRules(min_speed=50))
    assert strict.status == "no_swing_detected"


def test_visible_takeback_is_not_its_onset():
    result = analyze(times=list(range(670, 2650, 33)))
    assert result.phases[0].name == "backswing"
    assert result.keyframes.backswing_start is None
    assert result.keyframes.maximum_backswing is not None
    assert "backswing_truncated" in [w.code for w in result.warnings]


def test_cut_during_follow_through():
    result = analyze(times=list(range(0, 1400, 33)))
    assert result.keyframes.follow_through_end is None
    assert result.keyframes.recovery_reference is None


def test_single_position_jump_is_not_a_swing():
    assert analyze(motion=lambda t: 1.2 if t > 1000 else 0).status == "no_swing_detected"


@pytest.mark.parametrize("fps", [18, 30, 60])
@pytest.mark.parametrize("hand,mirror", [("left", -1), ("right", 1)])
def test_reacquired_wrist_only_supports_visible_sweep(fps, hand, mirror):
    result = analyze(fps=fps, hand=hand, mirror=mirror, width=640, height=480,
                     weak=range(int(.6 * fps), round(1.13 * fps)))
    assert result.status == "partial"
    assert "forward_swing_truncated" in {w.code for w in result.warnings}
    assert result.keyframes.forward_swing_start is None
    assert result.keyframes.maximum_backswing is None
    assert result.keyframes.estimated_contact is not None
    assert all(p.start.timestamp_ms >= 1100 for p in result.phases if p.name != "unclassified")


@pytest.mark.parametrize("fps", [18, 60])
def test_curved_finish_with_later_arm_movement(fps):
    # A projected arc wraps back across the body before the player walks away.
    def motion(ms):
        return np.interp(ms, [0, 400, 1000, 1150, 1250, 1350, 1450, 1550, 2000, 2400],
                         [0, 0, -1, -1, -.7, .4, .6, .1, .1, -.8])

    def height(ms):
        return np.interp(ms, [0, 1150, 1250, 1350, 1450, 1550, 2000, 2400],
                         [0, 0, .3, .3, -.2, -.45, -.45, 0])

    result = analyze(fps=fps, width=478, height=850, motion=motion,
                     wrist_height=height, translation=.5,
                     missing=range(round(1.6 * fps), round(1.95 * fps)))
    assert result.status == "partial"
    assert result.keyframes.recovery_reference is None
    assert 1200 <= result.keyframes.estimated_contact.timestamp_ms <= 1400
    assert "follow_through" in {p.name for p in result.phases}


@pytest.mark.parametrize("fps", [18, 60])
@pytest.mark.parametrize("translation", [0, 1.5])
def test_stationary_or_walking_with_tracking_break(fps, translation):
    result = analyze(fps=fps, missing=range(fps, fps + fps // 3), translation=translation,
                     motion=lambda t: .15 * math.sin(t / 100))
    assert result.status == "no_swing_detected"
