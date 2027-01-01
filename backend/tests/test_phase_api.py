import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings
from app.main import create_app
from app.services import phase_service
from tests.phase_fixtures import clip


@pytest.fixture
def case(tmp_path, clean_env, monkeypatch):
    settings = Settings(upload_dir=tmp_path / "uploads", pose_output_dir=tmp_path / "poses",
                        measurement_output_dir=tmp_path / "measurements", phase_output_dir=tmp_path / "phases")
    for directory in (settings.upload_dir, settings.pose_output_dir, settings.measurement_output_dir):
        directory.mkdir()
    uid = uuid4()
    pose, record = clip(uid=uid)
    video = settings.upload_dir / f"{uid}.mp4"
    video.write_bytes(b"sentinel file, no decoding")
    landmarks = settings.pose_output_dir / f"{uid}.json"
    measurements = settings.measurement_output_dir / f"{uid}.json"
    landmarks.write_bytes(pose.model_dump_json().encode())
    measurements.write_bytes(record.model_dump_json().encode())
    monkeypatch.setattr("app.services.pose_service.iter_poses", lambda *a: pytest.fail("inference"))
    with TestClient(create_app(settings)) as api:
        yield SimpleNamespace(
            api=api, url=f"/api/v1/videos/{uid}/phases", folder=settings.phase_output_dir / str(uid),
            video=video, pose=landmarks, measurement=measurements,
        )


def post(case, hand="right"):
    return case.api.post(case.url, json={"handedness": hand})


def test_persistence(case, monkeypatch):
    files = [case.video, case.pose, case.measurement]
    before = [p.read_bytes() for p in files]
    assert case.api.get(case.url).status_code == 404
    response = post(case)
    assert response.status_code == 200
    result = json.loads(response.content, parse_constant=pytest.fail)
    assert result["status"] == "detected"
    assert result["handedness"] == "right"
    assert result["schema_version"] == 1
    assert result["source_measurement"] and result["source_pose"]
    assert result["video"]["width"] == 800
    assert json.loads((case.folder / "right.json").read_bytes()) == result
    monkeypatch.setattr(phase_service, "detect_phases", lambda *a: pytest.fail("recalculation"))
    assert case.api.get(case.url).json() == result
    assert case.api.get(case.url + "/keyframes").json()["keyframes"] == result["keyframes"]
    assert [p.read_bytes() for p in files] == before
    assert case.api.get(case.url + "?handedness=left").status_code == 404


def test_hands_separate(case):
    right = post(case).json()
    left = post(case, "left").json()
    assert left["status"] == "no_swing_detected"
    assert case.api.get(case.url).status_code == 409
    assert case.api.get(case.url + "/keyframes").status_code == 409
    assert case.api.get(case.url + "?handedness=right").json() == right
    assert case.api.get(case.url + "?handedness=left").json() == left
    assert {p.name for p in case.folder.iterdir()} == {"right.json", "left.json"}


@pytest.mark.parametrize("body", [{}, {"handedness": "guess"}, {"handedness": None},
                                  {"handedness": "right", "file": "../x"}])
def test_validation(case, body):
    assert case.api.post(case.url, json=body).status_code == 422
    assert case.api.get(case.url + "?handedness=guess").status_code == 422
    assert case.api.get("/api/v1/videos/bad/phases").status_code == 422


@pytest.mark.parametrize("source", ["video", "pose", "measurement"])
def test_missing(case, source):
    assert post(case).status_code == 200
    getattr(case, source).unlink()
    assert post(case).status_code == 404
    assert case.api.get(case.url).status_code == 404


@pytest.mark.parametrize("source", ["pose", "measurement"])
def test_stale(case, source):
    assert post(case).status_code == 200
    path = getattr(case, source)
    path.write_bytes(path.read_bytes() + b" ")
    assert case.api.get(case.url).status_code == 409
    assert case.api.get(case.url + "/keyframes").status_code == 409
    assert post(case).status_code == (409 if source == "pose" else 200)


def test_invalid_files(case):
    assert post(case).status_code == 200
    (case.folder / "right.json").write_text("private info")
    response = case.api.get(case.url)
    assert response.status_code == 500 and "private" not in response.text
    case.measurement.write_text("{invalid")
    assert post(case).status_code == 500


def test_atomic_replace_and_release(case, monkeypatch):
    assert post(case).status_code == 200
    target = case.folder / "right.json"
    before = target.read_bytes()

    def fail(*args):
        raise OSError("private path")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", fail)
        response = post(case)
        assert response.status_code == 500 and "private" not in response.text
    assert target.read_bytes() == before
    assert list(case.folder.iterdir()) == [target]
    assert post(case).status_code == 200


def test_processing_lock(case, monkeypatch):
    entered, resume = Event(), Event()

    def pause(*args):
        entered.set()
        assert resume.wait(5)
        raise RuntimeError()

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=1) as pool:
        patch.setattr(phase_service, "detect_phases", pause)
        future = pool.submit(post, case)
        try:
            assert entered.wait(5)
            assert post(case, "left").status_code == 429
            assert case.api.get("/health").status_code == 200
        finally:
            resume.set()
        assert future.result().status_code == 500
    assert post(case).status_code == 200


def test_source_changes_during_analysis(case, monkeypatch):
    func = phase_service.detect_phases

    def change(*args):
        outcome = func(*args)
        case.measurement.write_bytes(case.measurement.read_bytes() + b" ")
        return outcome

    monkeypatch.setattr(phase_service, "detect_phases", change)
    assert post(case).status_code == 409
    assert not list(case.folder.iterdir())


def test_defaults_and_git(clean_env):
    assert Settings().phase_output_dir == BACKEND_DIR / "outputs/phases"
    subprocess.run(["git", "check-ignore", "-q", "outputs/phases/example/right.json"],
                   cwd=BACKEND_DIR, check=True)
    with pytest.raises(ValueError):
        Settings(phase_max_gap_ms=0)
