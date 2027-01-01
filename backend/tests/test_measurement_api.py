import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(measurement_case):
    with TestClient(create_app(measurement_case.settings)) as api:
        yield api


def test_summary_and_retrieval(client, measurement_case, monkeypatch):
    url = measurement_case.url
    assert client.get(url).status_code == 404
    response = client.post(url)
    assert response.status_code == 200
    summary = response.json()
    assert summary["status"] == "completed"
    assert summary["total_frames"] == 12
    assert summary["frames_processed"] == 4
    assert summary["frames_with_pose"] == 3
    assert summary["units"]["right_wrist_speed_px_s"] == "px/s"
    assert summary["statistics"]["right_wrist_speed_px_s"]["coverage_percent"] == 25
    monkeypatch.setattr("app.services.measurement_service.measure", lambda *a: pytest.fail("recalculation"))
    assert client.get(url).json() == summary
    frames = client.get(url + "/frames").json()
    assert frames["offset"] == 0 and frames["limit"] == 10
    assert [f["frame_index"] for f in frames["frames"]] == [0, 3, 6, 9]
    assert [f["timestamp_ms"] for f in frames["frames"]] == [0, 100, 200, 300]
    assert client.get(url + "/frames?offset=1&limit=2").json()["frames"] == frames["frames"][1:3]
    assert client.get(url + "/frames?offset=10").json()["frames"] == []
    assert client.get(url + "/frames?frame_index=3").json()["frames"] == frames["frames"][1:2]
    assert client.get(url + "/frames?frame_index=2").json()["frames"] == []
    assert frames["frames"][2]["pose_detected"] is False
    assert all(v is None for v in frames["frames"][2]["measurements"].values())


@pytest.mark.parametrize("query", ["offset=-1", "limit=0", "limit=101", "frame_index=-1", "limit=x"])
def test_invalid_pagination(client, measurement_case, query):
    assert client.get(measurement_case.url + "/frames?" + query).status_code == 422


def test_missing_inputs(client, measurement_case):
    case = measurement_case
    assert client.post("/api/v1/videos/bad/measurements").status_code == 422
    assert client.get("/api/v1/videos/bad/measurements/frames").status_code == 422
    assert client.post(case.url).status_code == 200
    case.pose.unlink()
    assert client.get(case.url).status_code == 404
    assert client.post(case.url).status_code == 404
    case.video.unlink()
    assert client.post(case.url).json()["detail"] == "Video not found."
    assert client.get(case.url + "/frames").status_code == 404


def test_stale(client, measurement_case):
    case = measurement_case
    assert client.post(case.url).status_code == 200
    case.pose.write_bytes(case.pose.read_bytes() + b" ")
    for suffix in ("", "/frames"):
        assert client.get(case.url + suffix).status_code == 409
    assert client.post(case.url).status_code == 200
    assert client.get(case.url).status_code == 200


def test_corrupt_files(client, measurement_case):
    case = measurement_case
    assert client.post(case.url).status_code == 200
    case.result.write_text("{private")
    response = client.get(case.url)
    assert response.status_code == 500
    assert "private" not in response.text
    case.pose.write_text("{private")
    response = client.post(case.url)
    assert response.status_code == 500
    assert "private" not in response.text


def test_no_pose(client, measurement_case):
    case = measurement_case
    data = json.loads(case.pose.read_bytes())
    data.update(frames_with_pose=0, frames_without_pose=4, detection_rate=0)
    for frame in data["frames"]:
        frame.update(pose_detected=False, landmarks=[])
    case.pose.write_text(json.dumps(data))
    response = client.post(case.url)
    assert response.status_code == 200
    summary = response.json()
    assert summary["status"] == "no_pose_detected"
    assert summary["coverage_percent"] == 0
    assert summary["warning_frame_counts"] == {"missing_pose": 4}
    assert all(v["mean"] is None for v in summary["statistics"].values())
