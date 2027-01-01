from contextlib import contextmanager
from types import SimpleNamespace

import numpy as np
import pytest

from courtlab_data import dataset as ds, forehand as fh, preprocessing as prep
from courtlab_data.arrays import columns, export, layout, verify_arrays
from courtlab_data.hand import estimate
from courtlab_data.references import exclusions
from courtlab_data.splits import PARTS, TARGET, assign, distribution


def test_selection_and_reservations(tmp_path, monkeypatch):
    monkeypatch.setattr(fh, "DATA", tmp_path)
    rows, plan, path, report, info = fh.selection(2026)
    assert info["labels"] == {"foreflat": 165, "foreopen": 165}
    assert info["expertise"] == {"beginner": 186, "expert": 144}
    assert len(rows) == 327 and report["complete"]
    assert fh.unique(rows+[ds.record("p1_smash_s1.avi", 1, "0"*40)]) == rows
    frozen = fh.read(ds.ROOT/"config/pilot_reservations.json")
    assert frozen.items() <= plan["participants"].items()
    assert assign(rows[::-1], frozen, 2026) == plan["participants"]
    for part in PARTS:
        assert set(report[part]["participant_counts"]) == set(TARGET)
    ds.write(path, plan)
    with pytest.raises(ValueError, match="frozen"):
        fh.selection(1)


@pytest.mark.parametrize("side", ["left", "right"])
def test_motion_and_review(side):
    seq = dict(mask=np.ones((20,33), bool), xy=np.zeros((20,33,2)), times=np.arange(20)*40)
    assert estimate(seq, {}, "abc")["estimated"] == "unknown"
    wrist = 15 if side == "left" else 16
    seq["xy"][:, [wrist, wrist-2], 0] = np.linspace(0,1,20)[:,None]
    review = dict(confirmed=True, checksum="abc", evidence="coach", handedness="left")
    hand = estimate(seq, review, "abc")
    assert hand["estimated"] == side and hand["effective"] == "left"
    assert estimate(seq, review, "other")["confirmed"] is None
    seq["mask"][:,15] = False
    assert estimate(seq, {}, "abc")["estimated"] == "unknown"


def test_reasons():
    item = dict(expertise="beginner", split="test", usable=False, original_label="smash")
    assert set(exclusions(item, {})) >= {"unknown_handedness", "unconfirmed_handedness",
        "missing_recording_review", "unknown_camera_perspective", "non_expert_participant",
        "unsupported_stroke", "wrong_partition", "insufficient_pose_coverage"}


def test_export_and_leakage(tmp_path):
    entries = []
    for i, part in enumerate(PARTS):
        for j, label in enumerate(TARGET):
            n = 2*i+j
            rid = str(n)
            entries.append(dict(recording_id=rid, checksum=rid, git_blob=rid, participant="p"+rid,
                                original_label=("foreflat","foreopen")[j], split=part, usable=True, expertise=label))
            data = {field: np.ones(shape, dtype) for field, shape, dtype in layout(32).values() if field}
            data["features"] *= n
            np.savez(tmp_path/(rid+".npz"), **data, checksum=rid)
    plan = dict(participants={r["participant"]:r["split"] for r in entries})
    assert not export(tmp_path, entries[:-1], plan, 32, 6)["ready"]
    with pytest.raises(ValueError, match="Incomplete"):
        verify_arrays(tmp_path, entries, plan)
    assert export(tmp_path, entries, plan, 32, 6)["ready"]
    verify_arrays(tmp_path, entries, plan)
    assert np.load(tmp_path/"sequences_train.npy").shape == (2,32,33,2)
    assert np.load(tmp_path/"X_train.npy").shape == (2,44)
    assert columns(["duration_s","coverage"]) == list(range(2,44))
    np.save(tmp_path/"y_train.npy", np.array([1,0], np.int64))
    with pytest.raises(ValueError, match="Misaligned"):
        verify_arrays(tmp_path, entries, plan)
    for key in ("participant", "checksum", "recording_id", "git_blob"):
        with pytest.raises(ValueError):
            distribution(entries[:-1]+[entries[-1] | {key:entries[0][key]}])


def test_pose_cache_version(tmp_path, monkeypatch):
    model = tmp_path/"dummy.task"
    model.write_bytes(b"demo")
    row = ds.record("p2_foreflat_s1.avi", 1, "1"*40)
    row.update(checksum="test", validation="accepted",
               video=dict(decoded=2, width=128, height=96, fps=25, duration_seconds=.08))
    calls = []

    @contextmanager
    def stream(*args):
        calls.append(1)
        yield [(0,0,[]), (1,40,[])]

    monkeypatch.setattr(prep, "verify", lambda *args: "test")
    monkeypatch.setattr(prep, "iter_poses", stream)
    settings = SimpleNamespace(pose_model_path=model)
    assert prep.poses(row, settings, tmp_path) == prep.poses(row, settings, tmp_path)
    assert len(calls) == 1
    monkeypatch.setattr(prep, "POSE_VERSION", "new")
    prep.poses(row, settings, tmp_path)
    assert len(calls) == 2
