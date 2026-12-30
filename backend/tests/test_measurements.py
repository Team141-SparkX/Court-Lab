"""Known 2D geometry in pixels, independent of video and inference."""
import math
from types import SimpleNamespace

import pytest

from app.computer_vision.measurements import (
    joint_angle, line_tilt, measure_frame, metric_stats, pixel_coordinates, wrist_motion,
)
from app.schemas.measurement import ImagePoint, ReliabilitySettings, SourceFrame
from app.schemas.pose import NAMES


RULES = ReliabilitySettings(min_visibility=0.6, min_separation_pixels=2, max_wrist_gap_ms=200)

# Torso is 40 px high. Ankles are 20 px apart. One arm bends and one stays straight.
BODY = {
    11: (40, 20), 12: (60, 20), 13: (30, 20), 14: (70, 20),
    15: (30, 30), 16: (80, 20), 23: (40, 60), 24: (60, 60),
    25: (40, 70), 26: (60, 70), 27: (40, 80), 28: (50, 70),
}


def source(index=0, timestamp=0, width=100, height=100, changes=None):
    coordinates = BODY | (changes or {})
    return SourceFrame(
        frame_index=index, timestamp_ms=timestamp, pose_detected=True,
        landmarks=[
            ImagePoint(landmark_id=i, name=NAMES[i], x=x / width, y=y / height,
                       visibility=0.9, presence=None)
            for i, (x, y) in coordinates.items()
        ],
    )


@pytest.mark.parametrize("end,angle", [
    ((-1, 0), 180), ((0, 1), 90), ((1, 1), 45), ((2, 0), 0),
])
def test_joint_angles(end, angle):
    assert joint_angle((1, 0), (0, 0), end) == pytest.approx(angle)


@pytest.mark.parametrize("bad", [None, (0, 0), (math.nan, 1), (1, math.inf), (1,), (1, 2, 3)])
def test_unavailable_geometry(bad):
    assert joint_angle(bad, (0, 0), (1, 0)) is None
    assert joint_angle((1, 0), (0, 0), bad) is None


@pytest.mark.parametrize("w,h", [(100, 200), (200, 100)])
def test_aspect_ratio(w, h):
    assert pixel_coordinates(0.125, 0.375, w, h) == (w / 8, 3 * h / 8)
    frame = source(width=w, height=h, changes={15: (40, 30)})
    assert measure_frame(frame, w, h, RULES).measurements["left_elbow_angle"] == pytest.approx(45)


def test_anatomical_sides_and_units():
    values = measure_frame(source(), 100, 100, RULES).measurements
    assert values["left_elbow_angle"] == pytest.approx(90)
    assert values["right_elbow_angle"] == pytest.approx(180)
    assert values["left_knee_angle"] == pytest.approx(180)
    assert values["left_knee_flexion"] == pytest.approx(0)
    assert values["right_knee_angle"] == pytest.approx(90)
    assert values["right_knee_flexion"] == pytest.approx(90)
    assert values["torso_inclination"] == 0
    assert values["shoulder_tilt"] == values["hip_tilt"] == 0
    assert values["stance_width_pixels"] == pytest.approx(math.sqrt(200))
    assert values["stance_width_normalised"] == pytest.approx(math.sqrt(200) / 40)
    assert values["left_wrist_x"] == 30
    assert values["right_wrist_y"] == 20


@pytest.mark.parametrize("end,expected", [
    ((1, 0), 0), ((1, -1), 45), ((1, 1), -45), ((0, 1), -90),
])
def test_line_tilt_order(end, expected):
    assert line_tilt((0, 0), end) == pytest.approx(expected)
    assert line_tilt(end, (0, 0)) == pytest.approx(expected)


def test_tilt_and_inclination_signs():
    tilted = source(changes={12: (60, 40), 24: (60, 40)})
    values = measure_frame(tilted, 100, 100, RULES).measurements
    assert values["shoulder_tilt"] == pytest.approx(-45)
    assert values["hip_tilt"] == pytest.approx(45)
    for shift in (-40, 40):
        moved = source(changes={11: (40 + shift, 20), 12: (60 + shift, 20)})
        values = measure_frame(moved, 100, 100, RULES).measurements
        assert values["torso_inclination"] == pytest.approx(math.copysign(45, shift))


@pytest.mark.parametrize("field,value,reason", [
    ("visibility", 0.59, "low_visibility"), ("visibility", None, "low_visibility"),
    ("presence", 0.1, "low_presence"), ("x", 1.01, "outside_frame"),
    ("y", -0.1, "outside_frame"), ("x", math.inf, "invalid_geometry"),
    ("y", math.nan, "invalid_geometry"), ("x", None, "missing_landmark"),
])
def test_bad_point_only_affects_dependent_metrics(field, value, reason):
    frame = source()
    setattr(frame.landmarks[0], field, value)
    result = measure_frame(frame, 100, 100, RULES)
    assert result.measurements["left_elbow_angle"] is None
    assert result.quality.unavailable_metrics["left_elbow_angle"] == reason
    assert result.measurements["right_elbow_angle"] == pytest.approx(180)
    assert result.measurements["hip_tilt"] == 0
    assert result.measurements["stance_width_normalised"] is None
    assert result.measurements["stance_width_pixels"] is not None


def test_degenerate_geometry():
    frame = source(changes={11: (40, 60), 12: (60, 60), 16: (70, 20)})
    result = measure_frame(frame, 100, 100, RULES)
    assert result.measurements["torso_inclination"] is None
    assert result.measurements["stance_width_normalised"] is None
    assert result.quality.unavailable_metrics["right_elbow_angle"] == "invalid_geometry"
    close = source(changes={12: (41, 20), 24: (40, 60)})
    values = measure_frame(close, 100, 100, RULES).measurements
    assert values["shoulder_tilt"] is None and values["hip_tilt"] is None


def test_crossed_projection_and_folded_arm_are_flags():
    frame = source(changes={23: (60, 60), 24: (40, 60), 15: (50, 20)})
    result = measure_frame(frame, 100, 100, RULES)
    assert "crossed_torso" in result.quality.warnings
    assert "left_elbow_projection_overlap" in result.quality.warnings
    assert result.measurements["left_elbow_angle"] == 0
    assert result.measurements["torso_inclination"] == 0


@pytest.mark.parametrize("elapsed,speed", [(50, 100), (100, 50), (200, 25)])
def test_sampled_wrist(elapsed, speed):
    previous = measure_frame(source(), 100, 100, RULES)
    assert previous.measurements["right_wrist_speed_px_s"] is None
    frame = source(5, elapsed, changes={16: (83, 24)})
    result = measure_frame(frame, 100, 100, RULES, previous)
    assert result.measurements["right_wrist_displacement"] == pytest.approx(5)
    assert result.measurements["right_wrist_speed_px_s"] == pytest.approx(speed)
    assert result.measurements["left_wrist_speed_px_s"] == 0


@pytest.mark.parametrize("ms,reason", [(0, "invalid_timestamp"), (-1, "invalid_timestamp"), (201, "time_gap")])
def test_wrist_gaps(ms, reason):
    assert wrist_motion((1, 2), (3, 4), ms, 200) == (None, None, reason)


def test_missing_wrist_breaks_chain():
    first = measure_frame(source(), 100, 100, RULES)
    mid = source(1, 50)
    mid.landmarks = [p for p in mid.landmarks if p.landmark_id != 15]
    second = measure_frame(mid, 100, 100, RULES, first)
    third = measure_frame(source(2, 100), 100, 100, RULES, second)
    assert second.measurements["left_wrist_x"] is None
    assert third.measurements["left_wrist_speed_px_s"] is None
    assert third.quality.unavailable_metrics["left_wrist_displacement"] == "previous_wrist_unavailable"


def stats(values, name="left_elbow_angle"):
    frames = [SimpleNamespace(frame_index=i * 3, measurements={name: v}) for i, v in enumerate(values)]
    return metric_stats(frames, name)


def test_known_stats():
    result = stats([0, None, 10, 50])
    assert result.valid_frames == 3 and result.unavailable_frames == 1
    assert result.coverage_percent == 75
    assert (result.mean, result.median, result.range) == (20, 10, 50)
    assert (result.minimum, result.maximum) == (0, 50)
    assert (result.min_frame_index, result.max_frame_index) == (0, 9)


def test_empty_stats():
    result = stats([None, None])
    assert result.valid_frames == result.coverage_percent == 0
    assert result.minimum is result.maximum is result.mean is result.median is result.range is None


def test_wrapped_stats():
    result = stats([89, -89], "shoulder_tilt")
    assert result.valid_frames == 2
    assert result.aggregates_withheld == "orientation_wrap_risk"
    assert result.mean is result.range is None
