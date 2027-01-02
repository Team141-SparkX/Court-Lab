import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services import evaluation_service, phase_service, scoring_service
from tests.phase_fixtures import clip
from tests.scoring_fixtures import REQUEST, synthetic

PROFILES = "/api/v1/reference-profiles"


@pytest.fixture
def case(tmp_path, clean_env):
    s = Settings(**{name: tmp_path / name for name in (
        "pose_output_dir", "measurement_output_dir", "phase_output_dir", "upload_dir",
        "evaluation_output_dir", "score_output_dir", "reference_profile_dir")})
    source, record = clip()
    uid = source.video_id
    for folder, data in [(s.pose_output_dir, source), (s.measurement_output_dir, record)]:
        folder.mkdir()
        (folder / f"{uid}.json").write_bytes(data.model_dump_json().encode())
    s.upload_dir.mkdir()
    (s.upload_dir / f"{uid}.mp4").write_bytes(b"unchanged")
    phase_service.generate_phases(uid, s, "right")
    evaluation_service.generate(uid, s, "right")
    with TestClient(create_app(s)) as api:
        yield SimpleNamespace(s=s, api=api, url=f"/api/v1/videos/{uid}/scores",
                              source=evaluation_service.location(uid, s, "right"),
                              target=scoring_service.location(s, uid, "right", "fixture"),
                              profile=s.reference_profile_dir / "test.json")


def install(case, **overrides):
    # Exercise the real catalog parser only inside pytest's disposable directory.
    data = synthetic().model_dump(mode="json") | {
        "source_type": "research_dataset", "phase_algorithm": phase_service.VERSION,
    } | overrides
    case.profile.parent.mkdir(exist_ok=True)
    case.profile.write_text(json.dumps(data))


def post(case, **changes):
    return case.api.post(case.url, json=REQUEST.model_dump() | changes)


def get(case, pid="fixture"):
    return case.api.get(case.url, params={"reference_profile_id": pid})


def test_empty_catalog_and_synthetic_isolation(case):
    before = case.source.read_bytes()
    assert case.api.get(PROFILES).json() == []
    case.profile.parent.mkdir()
    assert case.api.get(PROFILES).json() == []
    case.profile.write_text(synthetic().model_dump_json())
    assert case.api.get(PROFILES).json() == []
    assert post(case).status_code == 404
    data = case.api.post(case.url).json()
    assert data["status"] == "reference_required" and data["overall_similarity"] is None
    assert data["categories"] == data["metric_results"] == []
    assert case.api.get(case.url).json() == data
    assert before == case.source.read_bytes()


def test_old_phase_profile_cannot_score_current_motion(case):
    install(case, phase_algorithm="forehand-2d-v1")
    result = post(case).json()
    assert result["scored_metric_count"] == 0
    assert result["overall_similarity"] is None


def test_profiles_and_roundtrip(case):
    install(case, provenance="private source")
    profiles = case.api.get(PROFILES)
    assert "private source" not in profiles.text and str(case.profile) not in profiles.text
    assert profiles.json() == [case.api.get(PROFILES + "/fixture").json()]
    response = post(case)
    assert response.status_code == 200, response.text
    data = json.loads(response.content, parse_constant=pytest.fail)
    assert get(case).json() == data and data["scored_metric_count"] > 0
    summary = case.api.get(case.url + "/summary?reference_profile_id=fixture").json()
    assert "metric_results" not in summary and summary["status"] == data["status"]
    second = case.profile.with_name("other.json")
    second.write_text(case.profile.read_text().replace('"fixture"', '"alternate"'))
    assert post(case, reference_profile_id="alternate").is_success
    assert get(case, "alternate").json()["reference_profile_id"] == "alternate"
    assert get(case).json() == data


def test_catalog_errors(case):
    install(case, schema_version=2)
    assert case.api.get(PROFILES).status_code == 409
    case.profile.write_text("{")
    response = case.api.get(PROFILES)
    assert response.status_code == 500 and str(case.profile.parent) not in response.text
    install(case)
    case.profile.with_name("second.json").write_bytes(case.profile.read_bytes())
    assert case.api.get(PROFILES).status_code == 409


@pytest.mark.parametrize("change", ["profile", "source", "policy", "phase"])
def test_stale(case, change):
    install(case)
    assert post(case).is_success
    if change == "policy":
        case.s.scoring_policy.min_samples += 1
    else:
        path = (case.s.phase_output_dir / case.source.parent.name / "right.json"
                if change == "phase" else getattr(case, change))
        path.write_bytes(path.read_bytes() + b" ")
    assert get(case).status_code == 409


def test_invalid(case):
    assert case.api.get("/api/v1/videos/foo/scores").status_code == 422
    assert case.api.get(PROFILES + "/missing").status_code == 404
    assert post(case, reference_profile_id="../x").status_code == 422
    assert get(case, "a.b").status_code == 422
    assert case.api.get(case.url).status_code == 404
    assert case.api.get("/api/v1/scoring/rules").json()["policy"]["min_categories"] == 3
    assert case.url.replace(case.source.parent.name, "{video_id}") in case.api.get("/openapi.json").json()["paths"]
    case.source.write_text("{")
    assert case.api.post(case.url).status_code == 500
    case.source.unlink()
    assert case.api.post(case.url).status_code == 404


def test_wrong_conditions(case):
    install(case)
    result = post(case, camera="front").json()
    assert result["status"] == "incompatible_reference" and not result["categories"]


def test_corrupt_score(case):
    install(case)
    assert post(case).is_success
    case.target.write_text("{")
    assert get(case).status_code == 500


def test_atomic(case, monkeypatch):
    install(case)
    assert post(case).is_success
    before = case.target.read_bytes()

    def fail(path, target):
        assert path.parent == target.parent
        raise PermissionError

    monkeypatch.setattr(Path, "replace", fail)
    assert post(case).status_code == 500
    assert case.target.read_bytes() == before and not list(case.target.parent.glob("*.tmp"))


def test_concurrent_and_change(case, monkeypatch):
    install(case)
    assert post(case).is_success
    before = case.target.read_bytes()
    entered, release = Event(), Event()
    original = scoring_service.scorer.score

    def wait(*args):
        entered.set()
        assert release.wait(10)
        return original(*args)

    monkeypatch.setattr(scoring_service.scorer, "score", wait)
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(post, case)
        try:
            assert entered.wait(10)
            assert post(case).status_code == 409
            case.profile.write_bytes(case.profile.read_bytes() + b" ")
        finally:
            release.set()
        assert pending.result().status_code == 409
    assert before == case.target.read_bytes()
    assert post(case).is_success


def test_invalid_paths(tmp_path):
    with pytest.raises(ValueError):
        Settings(reference_profile_dir=tmp_path, score_output_dir=tmp_path)
