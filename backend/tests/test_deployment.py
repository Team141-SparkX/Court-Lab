import asyncio
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import main
from app.core import deployment
from app.core.config import Settings


@pytest.fixture
def production(tmp_path, monkeypatch, clean_env):
    monkeypatch.setattr(deployment, "RUNTIME", tmp_path / "runtime")
    monkeypatch.setattr(main, "STATIC", tmp_path / "static")
    (main.STATIC / "assets").mkdir(parents=True)
    (main.STATIC / "index.html").write_text("<html>Review</html>")
    (main.STATIC / "assets/app.js").write_text("window.loaded=true")
    return Settings(_env_file=None, app_env="production", frontend_url="https://example.org",
                    upload_dir=tmp_path / "development", ml_enabled=False)


def test_routes_and_admission(production):
    app = main.create_app(production)
    with TestClient(app) as client:
        assert "Review" in client.get("/").text
        assert "loaded" in client.get("/assets/app.js").text
        assert client.get("/docs").status_code == client.get("/health").status_code == 200
        assert client.get("/api/v1/ml/status").json()["status"] == "disabled"
        assert client.get("/api/v1/unknown").status_code == 404
        assert client.get("/runtime/uploads/test.mp4").status_code == 404
        path = "/api/v1/videos/upload"
        assert client.post(path, headers={"content-length": "60000000"}).status_code == 413
        assert client.post(path, headers={"transfer-encoding": "chunked"}).status_code == 411
        assert client.post("/api/v1/videos/unknown/analyze", content=b"x" * 65537).status_code == 413
        uid = uuid4()
        directory = app.state.settings.upload_dir
        directory.mkdir(parents=True)
        (directory / f"{uid}.mp4").write_bytes(b"example")
        res = client.get(f"/api/v1/videos/{uid}/original", headers={"Range": "bytes=0-1"})
        assert res.status_code == 206 and res.content == b"ex"
        assert "no-store" in res.headers["cache-control"]


def test_session_cleanup_is_scoped_and_preserves_fresh_results(production):
    s = deployment.production_settings(production)
    uid = str(uuid4())
    files = [s.upload_dir / (uid + ".mp4"), s.overlay_output_dir / (uid + ".mp4"),
             s.pose_output_dir / (uid + ".json"), s.measurement_output_dir / (uid + ".json"),
             s.phase_output_dir / uid / "right.json", s.evaluation_output_dir / uid / "left.json",
             s.score_output_dir / uid / "right-unselected.json", s.analysis_output_dir / (uid + ".status.json")]
    protected = [production.upload_dir / (uid + ".mp4"), s.upload_dir / "notes.txt"]
    for file in files + protected:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
        os.utime(file, (1, 1))
    files[-1].touch()
    deployment.expire(60)
    assert all(file.exists() for file in files)
    os.utime(files[-1], (1, 1))
    deployment.expire(60)
    assert all(not file.exists() for file in files)
    assert all(file.exists() for file in protected)


def test_active_request_blocks_cleanup_and_second_write(production, monkeypatch):
    demo = deployment.Demo(production)
    app = main.create_app(production)
    calls = []
    monkeypatch.setattr(deployment, "expire", calls.append)

    async def scenario():
        async def send(message):
            if "status" in message:
                assert message["status"] == 429

        async def process(scope, receive, send):
            await guard(scope, receive, send)
            task = asyncio.create_task(demo.sweep(app))
            await asyncio.sleep(0)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert not calls

        guard = demo.middleware(process)
        await guard({"type": "http", "path": "/api/v1/videos/upload", "method": "POST",
                     "headers": [(b"content-length", b"1")]}, None, send)
        assert not demo.active and not demo.writing

    asyncio.run(scenario())
