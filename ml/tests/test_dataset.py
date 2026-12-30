import hashlib
from io import BytesIO

import cv2
import numpy as np
import pytest

from courtlab_data import dataset as ds
from courtlab_data.preprocessing import inspect_video, validate
from courtlab_data.splits import PARTS, check, split


def row(data=b"video", name="p32_foreflat_s1.avi"):
    blob = hashlib.sha1(f"blob {len(data)}\0".encode()+data, usedforsecurity=False).hexdigest()
    return ds.record(name, len(data), blob)


@pytest.mark.parametrize("pid,level", [(1, "beginner"), (31, "beginner"), (32, "expert"), (55, "expert")])
def test_ids(pid, level):
    r = row(name=f"p{pid}_foreopen_s3.avi")
    assert (r["expertise"], r["repetition"], r["participant"]) == (level, 3, f"p{pid}")
    assert r["original_label"] == "foreopen" and r["stroke"] == "forehand"
    assert "VIDEO_RGB/forehand_openstands" in r["source_url"]


@pytest.mark.parametrize("name", ["p0_foreflat_s1.avi", "p56_foreflat_s1.avi", "p5_s1.avi",
                                  "p1_foo_s1.avi", "../p1_smash_s1.avi", "p1_serflat_s0.avi"])
def test_invalid_names(name):
    with pytest.raises(ValueError):
        row(name=name)


@pytest.mark.parametrize("label,stroke", [("backhand2h", "backhand"), ("backhand", "backhand"),
                                          ("serflat", "serve"), ("smash", "smash"), ("foreflat", "forehand")])
def test_classes(label, stroke):
    assert row(name=f"p2_{label}_s2.avi")["stroke"] == stroke


def test_manifest_and_selection():
    rows = [row(), row(name="p1_smash_s1.avi")]
    assert ds.select(rows, ["smash"], ["p1"], "beginner", 1) == [rows[1]]
    with pytest.raises(ValueError):
        ds.select(rows, limit=25)
    with pytest.raises(ValueError):
        ds.validate_manifest(rows*2)
    for field in ("participant", "path", "stroke", "source_url", "expertise"):
        with pytest.raises(ValueError):
            ds.validate_manifest([rows[0] | {field: "../other"}])


def test_failed_request(monkeypatch, tmp_path):
    def fail(*a, **kw):
        raise OSError("offline")
    monkeypatch.setattr(ds, "urlopen", fail)
    with pytest.raises(OSError, match="offline"):
        ds.download(row(), tmp_path, attempts=1)
    assert not ds.destination(row(), tmp_path).exists()


def test_resume_and_reuse(tmp_path, monkeypatch):
    path = ds.destination(row(), tmp_path)
    path.parent.mkdir(parents=True)
    path.with_suffix(".avi.part").write_bytes(b"vi")
    calls = []

    def receive(request, timeout):
        calls.append(request.get_header("Range"))
        response = BytesIO(b"deo")
        response.status = 206
        response.headers = {"Content-Range": "bytes 2-4/5"}
        return response

    monkeypatch.setattr(ds, "urlopen", receive)
    for _ in range(2):
        assert ds.download(row(), tmp_path) == hashlib.sha256(b"video").hexdigest()
    assert calls == ["bytes=2-"]
    path.write_bytes(b"other")
    with pytest.raises(ValueError, match="mismatch"):
        ds.download(row(), tmp_path)
    assert path.read_bytes() == b"other"


@pytest.mark.parametrize("data", [b"", b"corrupt"])
def test_invalid_video(tmp_path, data):
    path = tmp_path/"bad.avi"
    path.write_bytes(data)
    with pytest.raises(ValueError):
        inspect_video(path)


def make_avi(path):
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 25, (128, 96))
    assert out.isOpened()
    try:
        for i in range(6):
            out.write(np.full((96, 128, 3), i*10, np.uint8))
    finally:
        out.release()
    return path.read_bytes()


def test_avi_and_duplicate(tmp_path):
    data = make_avi(tmp_path/"sample.avi")
    rows = [row(data), row(data, "p2_smash_s2.avi")]
    for item in rows:
        path = ds.destination(item, tmp_path)
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
    assert validate(rows, tmp_path) == rows[:1]
    assert rows[0]["video"]["decoded"] == 6
    assert rows[0]["video"]["fps"] == 25
    assert rows[1]["error"] == "Duplicate recording"


def test_splits():
    rows = [row(name=f"p{i}_{action}_s1.avi") for i in range(1, 21)
            for action in ("foreflat", "backhand", "serflat", "smash")]
    for r in rows:
        r["checksum"] = r["filename"]
    parts, report = split(rows, 42)
    assert [len(report[key]["participants"]) for key in PARTS] == [14, 3, 3]
    assert all(not report[k]["missing_classes"] for k in PARTS)
    assert report == split(list(reversed(rows)), 42)[1]
    assert report["participant_overlap"] == report["duplicate_overlap"] == 0
    assert split(rows[:4], 42)[1]["status"] == "insufficient_participants"
    parts["test"][0]["checksum"] = parts["train"][0]["checksum"]
    with pytest.raises(ValueError):
        check(parts)
    with pytest.raises(ValueError):
        split(rows, 42)


def test_pilot_plan():
    # Use just the shipped metadata, independent of any local catalog refresh.
    import json
    entries = json.loads((ds.ROOT / "config/pilot.json").read_text())
    rows = ds.validate_manifest([ds.record(*entry) for entry in entries])
    assert len(rows) == len(ds.select(rows)) == 24
    assert {r["original_label"] for r in rows} == set(ds.CONFIG["classes"])
    assert len({r["participant"] for r in rows}) == 8
    assert len(ds.select(rows, expertise="expert", labels=["foreflat", "foreopen"])) == 12


def test_pipeline_isolated(tmp_path, monkeypatch):
    from courtlab_data import pipeline as pipe
    from app.schemas.pose import StoredPose, PoseFrame

    data = make_avi(tmp_path/"generated.avi")
    item = row(data)
    target = ds.destination(item, tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(data)
    monkeypatch.setattr(pipe, "DATA", tmp_path)
    monkeypatch.setattr(pipe, "REPORTS", tmp_path/"reports")
    monkeypatch.setattr(pipe, "catalog", lambda: [item])
    monkeypatch.setattr(pipe, "destination", lambda r: ds.destination(r, tmp_path))
    monkeypatch.setattr(pipe, "validate", lambda rows: validate(rows, tmp_path))
    frames = [PoseFrame(frame_index=i, timestamp_ms=i*40, pose_detected=False,
                        landmarks=[]) for i in range(6)]
    from uuid import UUID
    pose = StoredPose(schema_version=1, video_id=UUID(int=1), width=128, height=96,
                      fps=25, total_frames=6, duration_seconds=0.24, sampling_mode="explicit",
                      frame_step=1, effective_fps=25, frames_processed=6, frames_with_pose=0,
                      frames_without_pose=6, detection_rate=0, target_fps=None,
                      model="synthetic", frames=frames)
    monkeypatch.setattr(pipe, "poses", lambda *args: pose)
    pipe.process([item], 32, 42)
    with np.load(tmp_path/"processed"/(item["recording_id"]+".npz")) as arrays:
        assert arrays["xy"].shape == (32, 33, 2)
        assert arrays["features"].shape == (44,) and not arrays["mask"].any()
    assert "insufficient_reference_data" in (pipe.REPORTS/"references.json").read_text()
    assert "unknown" in (tmp_path/"processed/index.json").read_text()


def test_frozen_reservation(tmp_path, monkeypatch):
    from courtlab_data import pipeline as pipe
    monkeypatch.setattr(pipe, "DATA", tmp_path)
    monkeypatch.setattr(pipe, "REPORTS", tmp_path/"reports")
    rows = [row(name=f"p{i}_smash_s1.avi") | {"checksum": str(i)} for i in range(1, 9)]
    pipe.reserve(rows, 42)
    assert (tmp_path/"manifests/reserved.json").is_file()
    with pytest.raises(ValueError, match="frozen"):
        pipe.reserve(rows[:-1], 42)
