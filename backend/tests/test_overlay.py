"""Local generated MP4 and synthetic landmarks. No inference or network required."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.computer_vision import overlay_encoder
from app.core.config import Settings
from app.main import create_app
from app.schemas.pose import StoredPose
from app.services import overlay_service
from app.services.pose_service import make_frame


@pytest.fixture
def case(tmp_path, clean_env, video_bytes, monkeypatch):
    settings = Settings(upload_dir=tmp_path / "uploads", pose_output_dir=tmp_path / "poses",
                        overlay_output_dir=tmp_path / "overlays")
    settings.upload_dir.mkdir()
    settings.pose_output_dir.mkdir()
    uid = uuid4()
    video = settings.upload_dir / f"{uid}.mp4"
    video.write_bytes(video_bytes)
    pose_path = settings.pose_output_dir / f"{uid}.json"
    points = [SimpleNamespace(x=0.2 if i % 2 else 0.8, y=0.5, z=0, visibility=1)
              for i in range(33)]
    frames = [make_frame(i, i * 100, points if i != 4 else []) for i in range(0, 10, 2)]
    data = StoredPose(
        video_id=uid, schema_version=1, fps=10, width=64, height=48, model="synthetic",
        total_frames=10, frame_step=2, duration_seconds=1, frames_processed=5,
        frames_with_pose=4, frames_without_pose=1, detection_rate=0.8, sampling_mode="explicit",
        effective_fps=5, target_fps=None, frames=frames,
    )
    pose_path.write_text(data.model_dump_json())
    monkeypatch.setattr("app.services.pose_service.iter_poses", lambda *a: pytest.fail("inference"))
    with TestClient(create_app(settings)) as client:
        yield SimpleNamespace(client=client, url=f"/api/v1/videos/{uid}/overlay",
                              video=video, pose=pose_path, settings=settings,
                              output=settings.overlay_output_dir / video.name)


@pytest.mark.parametrize("i,kind", [(0, "detected"), (1, "interpolated"), (4, "none"), (9, "none")])
def test_preview(case, i, kind):
    response = case.client.get(f"{case.url}/frame/{i}")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["x-overlay-source"] == kind
    image = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)
    assert image.shape == (48, 64, 3)
    assert not case.output.parent.exists()
    if kind == "none":
        cap = cv2.VideoCapture(str(case.video))
        try:
            cap.set(cv2.CAP_PROP_POS_FRAMES, i)
            ok, frame = cap.read()
            assert ok
            assert response.content == cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()
        finally:
            cap.release()


@pytest.mark.parametrize("i", [-1, 10, "bad"])
def test_bad_index(case, i):
    assert case.client.get(f"{case.url}/frame/{i}").status_code == 422


def test_missing(case):
    assert case.client.get(case.url).status_code == 404
    for method, suffix in [("post", ""), ("get", ""), ("get", "/frame/0")]:
        assert case.client.request(method, "/api/v1/videos/bad/overlay" + suffix).status_code == 422
    case.pose.unlink()
    assert case.client.post(case.url).status_code == 404
    assert case.client.get(case.url + "/frame/0").status_code == 404
    case.video.unlink()
    assert case.client.post(case.url).json()["detail"] == "Video not found."
    assert case.client.get(case.url + "/frame/0").status_code == 404


def test_generation_and_playback(case):
    original = case.video.read_bytes(), case.pose.read_bytes()
    response = case.client.post(case.url)
    assert response.status_code == 200
    body = response.json()
    assert body["frames_with_overlay"] == 6
    assert body["interpolated_frames"] == 2
    assert body["frames_without_overlay"] == 4
    assert body["total_frames"] == 10
    assert body["duration_seconds"] == pytest.approx(1)
    assert body["overlay_url"] == case.url
    cap = cv2.VideoCapture(str(case.output))
    try:
        assert cap.get(cv2.CAP_PROP_FPS) == pytest.approx(10)
        assert cap.get(cv2.CAP_PROP_FRAME_COUNT) == 10
        for _ in range(10):
            ok, frame = cap.read()
            assert ok and frame.shape == (48, 64, 3)
        assert not cap.read()[0]
    finally:
        cap.release()
    assert original == (case.video.read_bytes(), case.pose.read_bytes())
    full = case.client.get(case.url)
    assert full.content == case.output.read_bytes()
    assert full.content.index(b"moov") < full.content.index(b"mdat")
    assert b"avc1" in full.content
    assert full.headers["content-type"] == "video/mp4"
    assert full.headers["content-disposition"].startswith("inline")
    part = case.client.get(case.url, headers={"Range": "bytes=5-31"})
    assert part.status_code == 206
    assert part.content == full.content[5:32]
    assert case.client.get(case.url, headers={"Range": "bytes=99999999-"}).status_code == 416
    assert case.client.get(case.url + "?download=true").headers["content-disposition"].startswith("attachment")
    case.pose.write_bytes(original[1] + b" ")
    assert case.client.get(case.url).status_code == 409


def test_encoder_failure(case, monkeypatch):
    assert case.client.post(case.url).status_code == 200
    before = case.output.read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(overlay_encoder.imageio_ffmpeg, "get_ffmpeg_exe", lambda: "missing-ffmpeg")
        assert case.client.post(case.url).status_code == 503

    def fail(*args):
        raise RuntimeError("private path")

    monkeypatch.setattr(overlay_service, "verify_output", fail)
    result = case.client.post(case.url)
    assert result.status_code == 500 and "private" not in result.text
    assert case.output.read_bytes() == before
    assert list(case.output.parent.iterdir()) == [case.output]
    assert not case.client.app.state.overlay_jobs


def test_no_usable_points(case):
    data = StoredPose.model_validate_json(case.pose.read_bytes())
    for frame in data.frames:
        for point in frame.landmarks:
            point.visibility = 0
    case.pose.write_text(data.model_dump_json())
    assert case.client.post(case.url).status_code == 400
    assert not case.output.parent.exists()


def test_busy(case, monkeypatch):
    entered, resume = Event(), Event()

    def block(*args):
        entered.set()
        assert resume.wait(5)
        raise RuntimeError("failure")

    monkeypatch.setattr(overlay_service, "source_data", block)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(case.client.post, case.url)
        try:
            assert entered.wait(5)
            assert case.client.post(f"/api/v1/videos/{uuid4()}/overlay").status_code == 429
            case.settings.max_concurrent_overlay_jobs = 2
            assert case.client.post(case.url).status_code == 429
            assert case.client.get("/health").status_code == 200
        finally:
            resume.set()
        assert future.result().status_code == 500
    assert not case.client.app.state.overlay_jobs


def test_odd_dimensions(tmp_path):
    source = SimpleNamespace(width=65, height=49, fps=10, duration_seconds=0.1, frame_count=1)
    path = tmp_path / "odd.mp4"
    with overlay_encoder.encode_mp4(path, source, "odd-test") as pipe:
        pipe.write(bytes(65 * 49 * 3))
    result = overlay_encoder.verify_output(path, source, "odd-test")
    assert (result["width"], result["height"]) == (66, 50)


def test_process_exit_cleanup(case, monkeypatch):
    import sys

    # Python rejects FFmpeg arguments and exits without producing a valid file.
    monkeypatch.setattr(overlay_encoder, "find_encoder", lambda: sys.executable)
    assert case.client.post(case.url).status_code == 500
    assert not list(case.output.parent.iterdir())
    assert not case.client.app.state.overlay_jobs


def test_changed_while_generating(case, monkeypatch):
    def change(*args):
        result = overlay_encoder.verify_output(*args)
        case.pose.write_bytes(case.pose.read_bytes() + b" ")
        return result

    monkeypatch.setattr(overlay_service, "verify_output", change)
    assert case.client.post(case.url).status_code == 409
    assert not list(case.output.parent.iterdir())


def test_disabled_interpolation(case):
    case.settings.overlay_interpolation_enabled = False
    response = case.client.get(case.url + "/frame/1", headers={"Origin": "http://localhost:5173"})
    assert response.headers["x-overlay-source"] == "none"
    assert "X-Overlay-Source" in response.headers["access-control-expose-headers"]
    summary = case.client.post(case.url).json()
    assert summary["frames_with_overlay"] == 4
    assert summary["interpolated_frames"] == 0


def test_separate_storage(tmp_path, clean_env):
    with pytest.raises(ValueError, match="separate"):
        Settings(upload_dir=tmp_path, overlay_output_dir=tmp_path)
