from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings
from app.main import create_app


@pytest.fixture
def client(clean_env, tmp_path):
    with TestClient(create_app(Settings(upload_dir=tmp_path / "uploads", pose_output_dir=tmp_path / "poses"))) as api:
        yield api


@pytest.fixture
def url(client, video_bytes):
    response = client.post(
        "/api/v1/videos/upload", files={"file": ("test.mp4", video_bytes, "video/mp4")}
    )
    assert response.status_code == 201
    return f"/api/v1/videos/{response.json()['video_id']}/pose"


def test_no_pose_real_model(client, url):
    folder = client.app.state.settings.upload_dir
    before = list(folder.iterdir())
    response = client.post(url, params={"frame_step": 3})
    assert response.status_code == 200
    assert response.json() == {
        "video_id": before[0].stem,
        "frame_step": 3,
        "sampling_mode": "explicit",
        "effective_fps": 10 / 3,
        "total_frames": 10,
        "duration_seconds": 1.0,
        "status": "no_pose_detected",
        "message": "No pose detected. Please upload a clearer video with the full body visible.",
        "landmark_count": 0,
        "frames_without_pose": 4,
        "detection_rate": 0.0,
        "frames_processed": 4,
        "frames_with_pose": 0,
        "first_pose": None,
    }
    assert client.get(url + "/landmarks").json()["frames"] == [
        {"frame_index": i, "timestamp_ms": i * 100, "pose_detected": False, "landmarks": []}
        for i in range(0, 10, 3)
    ]
    assert list(folder.iterdir()) == before
    before[0].unlink()


def test_missing_model(client, url, tmp_path):
    client.app.state.settings.pose_model_path = tmp_path / "missing.task"
    response = client.post(url)
    assert response.status_code == 503
    assert response.json() == {"detail": "Pose model unavailable."}


@pytest.mark.parametrize("step", ["0", "-1", "1.5", "abc"])
def test_invalid_step(client, url, step):
    assert client.post(url, params={"frame_step": step}).status_code == 422


def test_pose_lookup(client):
    assert client.post(f"/api/v1/videos/{uuid4()}/pose").status_code == 404
    assert client.post("/api/v1/videos/bad/pose").status_code == 422


def test_model_path(clean_env, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSE_MODEL_PATH", "models/custom.task")
    assert Settings().pose_model_path == BACKEND_DIR / "models/custom.task"


def test_failure(client, url, monkeypatch):
    def fail(*args):
        raise RuntimeError("private path")

    monkeypatch.setattr("app.services.pose_service.iter_poses", fail)
    response = client.post(url)
    assert response.status_code == 500
    assert "private" not in response.text


def test_pose_summary_keeps_first_detection(client, url, monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace

    point = SimpleNamespace(x=0.2, y=0.3, z=-0.1, visibility=0.9, presence=0.8)

    @contextmanager
    def poses(*args):
        yield iter([(0, 0, []), (1, 100, [point] * 33), (2, 200, [point] * 33)])

    monkeypatch.setattr("app.services.pose_service.iter_poses", poses)
    response = client.post(url)
    assert response.status_code == 200
    body = response.json()
    assert body["frames_processed"] == 3
    assert body["frames_with_pose"] == 2
    assert body["detection_rate"] == 2 / 3
    assert body["first_pose"] == {
        "pose_detected": True,
        "frame_index": 1,
        "timestamp_ms": 100,
        "landmarks": [
            dict(vars(point), landmark_id=i, name=name)
            for i, name in enumerate(EXPECTED_NAMES)
        ],
    }

    page = client.get(url + "/landmarks?offset=1&limit=1").json()
    assert page["frames"] == [body["first_pose"]]


EXPECTED_NAMES = """
nose left_eye_inner left_eye left_eye_outer right_eye_inner right_eye right_eye_outer
left_ear right_ear mouth_left mouth_right left_shoulder right_shoulder left_elbow
right_elbow left_wrist right_wrist left_pinky right_pinky left_index right_index
left_thumb right_thumb left_hip right_hip left_knee right_knee left_ankle right_ankle
left_heel right_heel left_foot_index right_foot_index
""".split()


@pytest.fixture
def empty_poses(monkeypatch):
    from contextlib import contextmanager

    @contextmanager
    def poses(path, model, step):
        yield ((i, i * 100, []) for i in range(0, 10, step))

    monkeypatch.setattr("app.services.pose_service.iter_poses", poses)
    return poses


def test_sampling_and_pages(client, url, empty_poses, monkeypatch, video_bytes):
    import json

    settings = client.app.state.settings
    settings.pose_target_fps = 3
    response = client.post(url).json()
    assert response["frame_step"] == 3
    assert response["sampling_mode"] == "automatic"
    assert response["effective_fps"] == pytest.approx(10 / 3)
    uid = response["video_id"]
    path = settings.pose_output_dir / f"{uid}.json"
    data = json.loads(path.read_bytes())
    assert data["schema_version"] == 1
    assert data["target_fps"] == 3
    assert data["frames_processed"] == len(data["frames"]) == 4
    assert data["width"] == 64 and data["height"] == 48
    assert data["fps"] == 10 and data["total_frames"] == 10
    assert data["model"] == settings.pose_model_path.name
    assert (settings.upload_dir / f"{uid}.mp4").read_bytes() == video_bytes

    with monkeypatch.context() as patch:
        patch.setattr("app.services.pose_service.iter_poses", lambda *args: pytest.fail("rerun"))
        page = client.get(url + "/landmarks?offset=2&limit=100").json()
        assert page["frames"] == data["frames"][2:]
        assert page["total_processed_frames"] == 4
        assert client.get(url + "/landmarks?offset=5").json()["frames"] == []

    full = client.post(url + "?frame_step=1").json()
    assert full["sampling_mode"] == "explicit"
    assert full["frames_processed"] == 10
    assert len(json.loads(path.read_bytes())["frames"]) == 10
    settings.pose_target_fps = 60
    assert client.post(url).json()["frame_step"] == 1


@pytest.mark.parametrize("params", ["limit=0", "limit=101", "offset=-1", "offset=x"])
def test_bad_page(client, url, params):
    assert client.get(url + "/landmarks?" + params).status_code == 422


def test_unavailable_results(client, url, empty_poses):
    assert client.get("/api/v1/videos/bad/pose/landmarks").status_code == 422
    assert client.get(f"/api/v1/videos/{uuid4()}/pose/landmarks").status_code == 404
    assert client.get(url + "/landmarks").status_code == 404
    assert client.post(url).status_code == 200
    path = next(client.app.state.settings.pose_output_dir.glob("*.json"))
    path.write_text('{"private":')
    result = client.get(url + "/landmarks")
    assert result.status_code == 500
    assert result.json() == {"detail": "Unable to read saved pose results."}


def test_atomic_failure(client, url, empty_poses, monkeypatch):
    from contextlib import contextmanager
    from pathlib import Path

    assert client.post(url).status_code == 200
    folder = client.app.state.settings.pose_output_dir
    path = next(folder.glob("*.json"))
    previous = path.read_bytes()

    @contextmanager
    def broken(*args):
        yield iter([(0, 0, []), (1, 100, [None])])

    def fail_replace(*args):
        raise OSError("private")

    with monkeypatch.context() as patch:
        patch.setattr("app.services.pose_service.iter_poses", broken)
        assert client.post(url).status_code == 500
    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", fail_replace)
        assert client.post(url + "?frame_step=2").status_code == 500
    assert list(folder.iterdir()) == [path]
    assert path.read_bytes() == previous
    assert client.post(url).status_code == 200


def test_capacity(client, url, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    from threading import Event

    entered, resume = Event(), Event()

    @contextmanager
    def waiting(*args):
        entered.set()
        assert resume.wait(5)
        yield iter([])

    monkeypatch.setattr("app.services.pose_service.iter_poses", waiting)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, url)
        try:
            assert entered.wait(5)
            assert client.post(url).status_code == 429
            assert client.get("/health").status_code == 200
        finally:
            resume.set()
        assert future.result().status_code == 400
    assert client.post(url).status_code == 400
    assert not list(client.app.state.settings.pose_output_dir.iterdir())


@pytest.mark.parametrize("invalid", [False, True])
def test_start_without_working_model(clean_env, tmp_path, video_bytes, invalid):
    model = tmp_path / "test.task"
    if invalid:
        model.write_bytes(b"invalid model")
    settings = Settings(pose_model_path=model, pose_output_dir=tmp_path / "results",
                        upload_dir=tmp_path / "uploads")
    with TestClient(create_app(settings)) as api:
        assert api.get("/health").status_code == 200
        response = api.post("/api/v1/videos/upload",
                            files={"file": ("shot.mp4", video_bytes, "video/mp4")})
        assert response.status_code == 201
        base = "/api/v1/videos/" + response.json()["video_id"]
        assert api.post(base + "/pose").status_code == 503
        assert api.get(base + "/metadata").status_code == 200
        assert not list(settings.pose_output_dir.iterdir())


def test_git_exclusions():
    import subprocess

    paths = ["models/test.task", "outputs/poses/test.json", "uploads/test.mp4",
             "outputs/poses/test.tmp", "models/test.tmp"]
    result = subprocess.run(["git", "check-ignore", *paths], cwd=BACKEND_DIR,
                            capture_output=True, text=True, check=True)
    assert result.stdout.splitlines() == paths


@pytest.mark.parametrize("fps,target,step", [(30, 10, 3), (60, 10, 6), (8, 10, 1), (30, 5, 6)])
def test_automatic_step(fps, target, step):
    from app.services.pose_service import automatic_step

    assert automatic_step(fps, target) == step


def test_optional_presence():
    from types import SimpleNamespace

    from app.services.pose_service import make_frame

    point = SimpleNamespace(x=-0.1, y=1.2, z=-0.4, visibility=0.0)
    frame = make_frame(0, 0, [point] * 33)
    assert frame.landmarks[0].presence is None
    assert frame.landmarks[0].visibility == 0.0
    assert frame.landmarks[0].x == -0.1


def test_pose_configuration(clean_env, monkeypatch):
    monkeypatch.setenv("POSE_TARGET_FPS", "5")
    monkeypatch.setenv("POSE_OUTPUT_DIR", "outputs/custom")
    monkeypatch.setenv("MAX_CONCURRENT_POSE_ANALYSES", "2")
    settings = Settings()
    assert settings.pose_output_dir == BACKEND_DIR / "outputs/custom"
    assert settings.pose_target_fps == 5
    slots = create_app(settings).state.pose_slots
    assert slots.acquire(False)
    assert slots.acquire(False)
    assert not slots.acquire(False)
    slots.release()
    slots.release()
