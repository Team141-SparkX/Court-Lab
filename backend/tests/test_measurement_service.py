import json
import subprocess
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.core.config import BACKEND_DIR, Settings
from app.services.measurement_service import generate_measurements, read_measurements


def test_preservation_and_serialisation(measurement_case, monkeypatch):
    case = measurement_case
    original = case.pose.read_bytes(), case.video.read_bytes()
    monkeypatch.setattr("app.services.pose_service.iter_poses", lambda *a: pytest.fail("inference"))
    monkeypatch.setattr("app.services.video_service.extract_metadata", lambda *a: pytest.fail("decode"))
    summary = generate_measurements(case.uid, case.settings)
    assert (case.pose.read_bytes(), case.video.read_bytes()) == original
    doc = json.loads(case.result.read_bytes(), parse_constant=pytest.fail)
    assert doc["summary"] == summary.model_dump(mode="json")
    assert doc["schema_version"] == 1
    assert doc["frames"][1]["measurements"]["right_wrist_speed_px_s"] == pytest.approx(100)
    assert doc["frames"][3]["measurements"]["right_wrist_speed_px_s"] is None
    assert not list(case.result.parent.glob("*.tmp"))


def test_failed_replacement(measurement_case, monkeypatch):
    case = measurement_case
    generate_measurements(case.uid, case.settings)
    before = case.result.read_bytes()

    def fail(*args):
        raise OSError("private")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(HTTPException) as error:
        generate_measurements(case.uid, case.settings)
    assert error.value.status_code == 500
    assert "private" not in error.value.detail
    assert case.result.read_bytes() == before
    assert list(case.result.parent.iterdir()) == [case.result]


def test_partial_points_and_duplicate_time(measurement_case):
    case = measurement_case
    pose = json.loads(case.pose.read_bytes())
    frame = pose["frames"][1]
    frame["timestamp_ms"] = 0
    frame["landmarks"].pop(13)
    case.pose.write_text(json.dumps(pose))
    generate_measurements(case.uid, case.settings)
    result = read_measurements(case.uid, case.settings).frames[1]
    assert result.quality.unavailable_metrics["left_elbow_angle"] == "missing_landmark"
    assert result.quality.unavailable_metrics["right_wrist_speed_px_s"] == "invalid_timestamp"
    assert result.measurements["right_knee_angle"] is not None


def test_changed_source_during_calculation(measurement_case, monkeypatch):
    from app.services import measurement_service

    case = measurement_case
    calculate = measurement_service.measure

    def change(*args):
        result = calculate(*args)
        case.pose.write_bytes(case.pose.read_bytes() + b" ")
        return result

    monkeypatch.setattr(measurement_service, "measure", change)
    with pytest.raises(HTTPException) as error:
        generate_measurements(case.uid, case.settings)
    assert error.value.status_code == 409
    assert not case.result.exists()
    assert not list(case.result.parent.iterdir())


def test_settings_and_git(clean_env, monkeypatch):
    assert Settings().measurement_output_dir == BACKEND_DIR / "outputs/measurements"
    subprocess.run(["git", "check-ignore", "-q", "outputs/measurements/test.json"],
                   cwd=BACKEND_DIR, check=True)
    monkeypatch.setenv("MEASUREMENT_OUTPUT_DIR", "outputs/custom")
    monkeypatch.setenv("MEASUREMENT_MIN_VISIBILITY", "0.8")
    monkeypatch.setenv("MEASUREMENT_MIN_SEPARATION_RATIO", "0.01")
    monkeypatch.setenv("MEASUREMENT_MAX_WRIST_GAP_MS", "100")
    settings = Settings()
    assert settings.measurement_output_dir == BACKEND_DIR / "outputs/custom"
    assert settings.measurement_min_visibility == 0.8
    assert settings.measurement_min_separation_ratio == 0.01
    assert settings.measurement_max_wrist_gap_ms == 100
    with pytest.raises(ValueError, match="separate"):
        Settings(measurement_output_dir=settings.pose_output_dir)
