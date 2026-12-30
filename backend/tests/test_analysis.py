from types import SimpleNamespace
from uuid import UUID, uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.schemas.analysis import ModelStatus
from app.schemas.pose import NAMES, StoredPose
from app.services import analysis_service as jobs, prediction_service as ml, feedback_service
from tests.phase_fixtures import clip


@pytest.fixture
def case(clean_env,tmp_path,video_bytes,monkeypatch):
    s = Settings(**{name:tmp_path/name for name in Settings.model_fields if name.endswith("_dir")})
    app = create_app(s)
    with TestClient(app) as api:
        upload = api.post("/api/v1/videos/upload",files={"file":("one.mp4",video_bytes,"video/mp4")})
        uid = UUID(upload.json()["video_id"])
        c = SimpleNamespace(s=s,api=api,uid=uid,state=app.state,base=f"/api/v1/videos/{uid}",
                            calls=[],stages=[],empty=False)
        real_save = jobs.save

        def save(path,value):
            if hasattr(value,"current_stage"):
                c.stages.append(value.current_stage)
            real_save(path,value)

        def pose(uid,s,step):
            c.calls.append(step)
            src,_ = clip(uid=uid)
            frames = []
            for f in src.frames:
                points = {p.landmark_id:p for p in f.landmarks}
                lm = [dict(landmark_id=i,name=name,x=points[i].x if i in points else .5,
                           y=points[i].y if i in points else .5,z=0,visibility=.95)
                      for i,name in enumerate(NAMES)]
                frames.append(dict(frame_index=f.frame_index,timestamp_ms=f.timestamp_ms,
                                   pose_detected=not c.empty,landmarks=[] if c.empty else lm))
            data = src.model_dump()
            if c.empty:
                data.update(frames_with_pose=0,frames_without_pose=len(frames),detection_rate=0)
            stored = StoredPose(**(data | dict(frames=frames,model="synthetic",target_fps=None)))
            real_save(s.pose_output_dir/f"{uid}.json",stored)

        monkeypatch.setattr(jobs,"save",save)
        monkeypatch.setattr(jobs.pose_service,"analyze_pose",pose)
        def overlay(uid,s):
            s.overlay_output_dir.mkdir(exist_ok=True)
            (s.overlay_output_dir/f"{uid}.mp4").write_bytes(b"fixture")
        monkeypatch.setattr(jobs.overlay_service,"generate_overlay",overlay)
        monkeypatch.setattr(jobs.overlay_service,"overlay_file",lambda uid,s:s.overlay_output_dir/f"{uid}.mp4")
        monkeypatch.setattr("app.api.videos.overlay_file",jobs.overlay_service.overlay_file)
        yield c


def start(c,hand="right"):
    response = c.api.post(c.base+"/analyze",json={"handedness":hand})
    assert response.status_code == 202 and response.json()["status"]=="queued"
    return c.api.get(c.base+"/status").json()


def test_workflow(case):
    c = case
    assert c.api.get(c.base+"/status").json()["status"] == "uploaded"
    assert c.api.get(c.base+"/results").status_code == 409
    assert c.api.get("/api/v1/ml/status").json()["status"] == "disabled"
    assert start(c)["status"] in ("completed","partial")
    assert c.stages == [*jobs.STAGES,"saving","finished"]
    result = c.api.get(c.base+"/results").json()
    summary = c.api.get(c.base+"/results/summary").json()
    assert "evaluation" not in summary and "observations" not in summary["feedback"]
    assert len(result["evaluation"]["results"]) == len(feedback_service.TEXT) == 20
    assert result["scoring"] == {"status":"reference_required","overall_similarity":None}
    assert result["classification"] == c.api.get(c.base+"/prediction").json()
    assert result["feedback"] == c.api.get(c.base+"/feedback").json()
    cards = result["feedback"]["primary_observations"]
    assert 0 < len(cards) <= 3
    assert len({a["id"] for a in result["feedback"]["practice_suggestions"]}) == len(cards)
    for card in cards:
        source = next(f for f in result["evaluation"]["results"] if f["rule_id"]==card["id"])
        assert card["value"] == source["observed_value"]
        assert card["start"] in source["supporting_frames"]
    for key in ("original_url","overlay_url"):
        response = c.api.get(summary["video"][key],headers={"Range":"bytes=0-3"})
        assert response.status_code == 206 and response.headers["content-type"] == "video/mp4"
    start(c)
    assert c.api.get(c.base+"/results").json() == result
    start(c,"left")
    assert c.calls == [1] and c.api.get(c.base+"/results").json()["handedness"] == "left"
    path = c.s.evaluation_output_dir/str(c.uid)/"left.json"
    path.write_bytes(path.read_bytes()+b" ")
    assert c.api.get(c.base+"/results").status_code == 409


def test_empty(case):
    case.empty = True
    assert start(case)["status"] == "insufficient_data"
    data = case.api.get(case.base+"/results").json()
    assert not data["feedback"]["practice_suggestions"] and data["feedback"]["recording_improvements"]
    assert data["video"]["overlay_url"] is None


def test_optional_failure(case,monkeypatch):
    def fail(*a):
        raise RuntimeError("private")
    monkeypatch.setattr(jobs.overlay_service,"generate_overlay",fail)
    case.s.ml_enabled = True
    case.s.ml_model_path = case.s.upload_dir/"absent.joblib"
    assert start(case)["status"] == "partial"
    data = case.api.get(case.base+"/results").json()
    assert data["classification"]["status"] == "model_unavailable"
    assert data["feedback"]["observations"] and "overlay_unavailable" in data["warnings"]


def test_failure_and_retry(case,monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(jobs.pose_service,"analyze_pose",lambda *a:None)
        assert start(case)["status"] == "failed"
    assert start(case)["progress"] == 100


def test_validation_and_restart(case):
    c = case
    assert c.api.post(c.base+"/analyze",json={"handedness":"unknown"}).status_code == 422
    assert c.api.get("/api/v1/videos/bad/status").status_code == 422
    assert c.api.get(f"/api/v1/videos/{uuid4()}/status").status_code == 404
    jobs.queue(c.uid,"left",c.state)
    assert c.api.post(c.base+"/analyze",json={"handedness":"right"}).status_code == 409
    assert jobs.status(c.uid,create_app(c.s).state).status == "failed"
    assert "/api/v1/videos/{video_id}/results/summary" in c.api.get("/openapi.json").json()["paths"]


def test_model_guard(case):
    s = case.s
    s.ml_enabled = True
    s.ml_model_path = s.upload_dir/"forehand_classifier.joblib"
    s.ml_model_path.write_bytes(b"untrusted")
    assert ml.available(s)[0].status == "model_unavailable"


def test_prediction(case,monkeypatch):
    monkeypatch.syspath_prepend(str(ml.BACKEND_DIR.parent/"ml"))
    class Model:
        def predict(self,x):
            assert x.shape == (1,44)
            return [1]
    monkeypatch.setattr(ml,"available",lambda s:(ModelStatus(status="available",model_id="fixture"),Model()))
    assert start(case)["progress"] == 100
    response = case.api.get(case.base+"/prediction").json()
    assert response["status"] == "expert_pattern" and response["experimental"] and "confidence" not in response
    monkeypatch.setattr(ml,"extract",lambda *a:(np.ones(42),{}))
    pose = SimpleNamespace(frame_step=1,frames_processed=10,total_frames=10,detection_rate=1)
    assert ml.predict(case.s,pose,None,"completed").status == "insufficient_data"


def test_corrupt_retry(case):
    start(case)
    path = jobs.location(case.uid,case.s,"result")
    path.write_text("broken")
    assert case.api.get(case.base+"/results").status_code == 500
    assert start(case)["progress"] == 100
    assert case.api.get(case.base+"/results").status_code == 200


def test_grouping_and_parity(case,monkeypatch):
    monkeypatch.syspath_prepend(str(ml.BACKEND_DIR.parent/"ml"))
    from courtlab_data.preprocessing import measurements, normalise, resample
    from courtlab_data.features import features
    start(case)
    pose,_ = jobs.pose_service.load_pose(case.uid,case.s)
    saved = jobs.measurement_service.read_measurements(case.uid,case.s)
    values, fixed = ml.extract(pose,saved)
    _, offline = measurements(pose,case.s)
    seq = normalise(pose,offline.summary.reliability)
    np.testing.assert_array_equal(values,features(seq,offline,150))
    np.testing.assert_array_equal(fixed["xy"],resample(seq)["xy"])
    assert fixed["xy"].shape == (32,33,2)


def test_capacity_and_error_privacy(case,monkeypatch):
    c = case
    c.state.analysis_jobs.update(uuid4() for _ in range(3))
    assert c.api.post(c.base+"/analyze",json={"handedness":"left"}).status_code == 429
    c.state.analysis_jobs.clear()
    def fail(*a):
        raise RuntimeError("SECRET")
    monkeypatch.setattr(jobs.pose_service,"analyze_pose",fail)
    progress = start(c)
    assert progress["status"] == "failed" and "SECRET" not in progress["message"]
