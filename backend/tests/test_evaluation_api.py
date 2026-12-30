import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services import evaluation_service as service, phase_service
from tests.phase_fixtures import clip


@pytest.fixture
def case(tmp_path, clean_env, monkeypatch):
    s = Settings(**{key: tmp_path / key for key in (
        "upload_dir", "pose_output_dir", "measurement_output_dir", "phase_output_dir",
        "evaluation_output_dir")})
    source, record = clip()
    uid = source.video_id
    video = s.upload_dir / f"{uid}.mp4"
    pose = s.pose_output_dir / f"{uid}.json"
    measurement = s.measurement_output_dir / f"{uid}.json"
    for path, data in [(video, b"sentinel"), (pose, source.model_dump_json().encode()),
                       (measurement, record.model_dump_json().encode())]:
        path.parent.mkdir()
        path.write_bytes(data)
    phase_service.generate_phases(uid, s, "right")
    phase = s.phase_output_dir / str(uid) / "right.json"
    for module, name in [("pose_service", "iter_poses"), ("phase_service", "generate_phases")]:
        monkeypatch.setattr(f"app.services.{module}.{name}", lambda *args: pytest.fail("reprocessing"))
    with TestClient(create_app(s)) as api:
        yield SimpleNamespace(api=api, url=f"/api/v1/videos/{uid}/evaluation", s=s,
                              video=video, pose=pose, measurement=measurement, phase=phase,
                              target=service.location(uid, s, "right"))


def test_roundtrip(case):
    sources = [case.video, case.pose, case.measurement, case.phase]
    before = [p.read_bytes() for p in sources]
    assert case.api.get(case.url).status_code == 404
    response = case.api.post(case.url, json={"handedness": "right"})
    assert response.status_code == 200, response.text
    result = json.loads(response.content, parse_constant=pytest.fail)
    assert result == json.loads(case.target.read_bytes()) == case.api.get(case.url).json()
    summary = case.api.get(case.url + "/summary").json()
    assert "results" not in summary and sum(summary["counts"].values()) == 20
    assert summary["evaluated_rules"] > 0
    phase = case.api.get(case.url + "/phases/forward_swing").json()
    assert phase["results"] == [r for r in result["results"] if "forward_swing" in r["phases"]]
    registry = case.api.get("/api/v1/evaluation/rules").json()
    assert [r["rule_id"] for r in registry["rules"]] == [r["rule_id"] for r in result["results"]]
    assert before == [p.read_bytes() for p in sources]


@pytest.mark.parametrize("field", ["video", "pose", "measurement", "phase"])
def test_missing(case, field):
    getattr(case, field).unlink()
    assert case.api.post(case.url).status_code == 404


@pytest.mark.parametrize("field", ["pose", "measurement", "phase"])
def test_stale(case, field):
    assert case.api.post(case.url).status_code == 200
    source = getattr(case, field)
    source.write_bytes(source.read_bytes() + b" ")
    assert case.api.get(case.url).status_code == 409
    if field != "phase":
        assert case.api.post(case.url).status_code == 409


def test_policy_change(case):
    assert case.api.post(case.url).status_code == 200
    case.s.evaluation_min_frames = 50
    assert case.api.get(case.url).status_code == 409
    assert case.api.post(case.url).json()["status"] == "insufficient_data"


@pytest.mark.parametrize("field", ["phase", "pose", "measurement", "target"])
def test_corrupt(case, field):
    assert case.api.post(case.url).status_code == 200
    getattr(case, field).write_text("{")
    request = case.api.get if field == "target" else case.api.post
    assert request(case.url).status_code == 500


def test_bad_requests(case):
    assert case.api.get(f"/api/v1/videos/{uuid4()}/evaluation").status_code == 404
    assert case.api.get("/api/v1/videos/invalid/evaluation").status_code == 422
    assert case.api.get(case.url + "/phases/invalid").status_code == 422
    assert case.api.post(case.url, json={"handedness": "../right"}).status_code == 422
    assert case.api.post(case.url, json={"handedness": "left"}).status_code == 404
    case.phase.with_name("left.json").write_bytes(case.phase.read_bytes())
    assert case.api.post(case.url).status_code == 409
    assert case.api.post(case.url, json={"handedness": "left"}).status_code == 500


def test_failed_replace(case, monkeypatch):
    assert case.api.post(case.url).is_success
    before = case.target.read_bytes()

    def fail(path, target):
        assert path.parent == target.parent and path.suffix == ".tmp"
        assert json.loads(path.read_bytes())["registered_rules"] == 20
        raise PermissionError

    monkeypatch.setattr(Path, "replace", fail)
    assert case.api.post(case.url).status_code == 500
    assert case.target.read_bytes() == before
    assert not list(case.target.parent.glob("*.tmp"))


def test_concurrent_and_changed_source(case, monkeypatch):
    assert case.api.post(case.url).is_success
    before = case.target.read_bytes()
    entered, release = Event(), Event()
    original = service.evaluator.evaluate

    def pause(*args):
        entered.set()
        assert release.wait(10)
        return original(*args)

    monkeypatch.setattr(service.evaluator, "evaluate", pause)
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(case.api.post, case.url)
        try:
            assert entered.wait(10)
            assert case.api.post(case.url).status_code == 409
            case.phase.write_bytes(case.phase.read_bytes() + b" ")
        finally:
            release.set()
        assert job.result().status_code == 409
    assert before == case.target.read_bytes()
    assert not list(case.target.parent.glob("*.tmp"))
    assert case.api.post(case.url).is_success


@pytest.mark.parametrize("status", ["ambiguous", "no_swing_detected", "insufficient_data"])
def test_non_evaluable(case, status):
    data = json.loads(case.phase.read_bytes())
    data.update(status=status, phases=[], contact_window=None, keyframes={})
    case.phase.write_text(json.dumps(data))
    result = case.api.post(case.url).json()
    assert result["status"] == status and result["evaluated_rules"] == 0
    assert case.api.get(case.url + "/phases/recovery").json()["summary"] is None


def test_storage_collision(tmp_path):
    with pytest.raises(ValueError, match="separate"):
        Settings(phase_output_dir=tmp_path, evaluation_output_dir=tmp_path)
