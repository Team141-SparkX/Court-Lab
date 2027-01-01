"""Host-side acceptance test. Uses only an explicitly supplied local development clip."""
import argparse
from pathlib import Path
import re
import subprocess
from time import monotonic, sleep

import httpx


def metrics(container):
    if container:
        subprocess.run(["docker", "exec", container, "sh", "-c",
                        "cd /sys/fs/cgroup && grep . memory.current memory.events && "
                        "if test -r memory.peak; then grep . memory.peak /dev/null; fi"], check=True)


def check(client, args):
    def get(path):
        return client.get(path).raise_for_status().json()

    assert get("/health")["status"] == "healthy"
    metrics(args.container)
    page = client.get("/").raise_for_status().text
    assets = re.findall(r'"(/assets/[^"]+)"', page)
    assert assets and "CourtLab" in page
    for asset in assets:
        assert "127.0.0.1:8000" not in client.get(asset).raise_for_status().text
    assert "/api/v1/videos/upload" in get("/openapi.json")["paths"]
    assert get("/api/v1/ml/status") == dict(status="available", experimental=True,
                                           model_id="thetis-forehand-c3837a880299")
    print("Ready, model verified", flush=True)
    metrics(args.container)
    for attempt in range(args.repeat):
        with args.clip.open("rb") as stream:
            response = client.post("/api/v1/videos/upload", files={"file": ("demo.mp4", stream, "video/mp4")})
        base = "/api/v1/videos/" + response.raise_for_status().json()["video_id"]
        start = monotonic()
        client.post(base + "/analyze", json={"handedness": args.hand}).raise_for_status()
        while monotonic() - start < 600:
            item = get(base + "/status")
            if item["status"] not in ("queued", "processing"):
                break
            sleep(.3)
        elapsed = monotonic() - start
        assert item["status"] in ("completed", "partial"), item["message"]
        data = get(base + "/results")
        assert data["pose"]["detected_frames"] and data["phases"] and data["measurements"]["statistics"]
        assert data["feedback"]["primary_observations"][0]["cue"]
        assert data["classification"]["status"] in ("beginner_pattern", "expert_pattern")
        for key in ("original_url", "overlay_url"):
            path = data["video"][key]
            assert path and path.startswith(base + "/")
            part = client.get(path, headers={"Range": "bytes=0-99"})
            assert part.status_code == 206 and len(part.content) == 100
        print(attempt + 1, round(elapsed, 2), "seconds", data["status"], data["pose"],
              data["classification"]["status"], data["stage_seconds"], flush=True)
        metrics(args.container)
    if args.expiry_timeout:
        deadline = monotonic() + args.expiry_timeout
        while monotonic() < deadline:
            if client.get(base + "/status").status_code == 404:
                assert client.get(base + "/original").status_code == 404
                assert client.get(base + "/overlay").status_code == 404
                print("Expired")
                return
            sleep(1)
        raise TimeoutError("Session still available")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", type=Path)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--repeat", type=int, choices=range(1, 11), default=2)
    parser.add_argument("--hand", choices=("right", "left"), default="right")
    parser.add_argument("--container", help="Local Docker container name for cgroup v2 metrics")
    parser.add_argument("--expiry-timeout", type=int, default=0)
    options = parser.parse_args()
    with httpx.Client(base_url=f"http://127.0.0.1:{options.port}", trust_env=False, timeout=90) as local:
        check(local, options)
