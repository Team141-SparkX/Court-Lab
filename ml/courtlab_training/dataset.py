"""Read-only checks. The development loader never opens test payloads."""
from dataclasses import dataclass
from hashlib import sha256
import json
import numpy as np

from courtlab_data.features import SCHEMA
from courtlab_data.forehand import OUT, read, selection
from courtlab_data.splits import PARTS, TARGET, distribution
from . import SEED


@dataclass
class Batch:
    X: np.ndarray
    y: np.ndarray
    groups: np.ndarray
    styles: np.ndarray


def check_arrays(X, y, mask, rows):
    if X.shape != (len(rows), len(SCHEMA)) or X.dtype.kind != "f":
        raise ValueError("Invalid feature shape or type")
    if mask.dtype != bool or not np.array_equal(mask, np.isfinite(X)):
        raise ValueError("Feature mask mismatch")
    if y.dtype.kind not in "iu" or not np.array_equal(y, [TARGET[r["expertise"]] for r in rows]):
        raise ValueError("Invalid labels or row alignment")
    if set(y) != {0, 1}:
        raise ValueError("Missing class")
    return Batch(X, y, np.array([r["participant"] for r in rows]), np.array([r["original_label"] for r in rows]))


def load_part(part, rows, root=OUT):
    X, y, mask = [np.load(root/f"{name}_{part}.npy", allow_pickle=False)
                  for name in ("X", "y", "feature_mask")]
    batch = check_arrays(X, y, mask, rows)
    for i, row in enumerate(rows):
        with np.load(root/(row["recording_id"]+".npz"), allow_pickle=False) as source:
            if (source["checksum"].item() != row["checksum"]
                    or not np.array_equal(source["features"], X[i], equal_nan=True)
                    or not np.array_equal(source["feature_mask"], mask[i])):
                raise ValueError("Row does not match source " + row["recording_id"])
    return batch


def validate_schema(names, mapping):
    if names != SCHEMA or len(names) != 44 or mapping != TARGET:
        raise ValueError("Incompatible feature schema or class mapping")


def inventory():
    rows, plan, path, planned, info = selection(SEED)
    summary = read(OUT/"dataset_summary.json")
    manifest = read(OUT/"split_manifest.json")
    validate_schema(read(OUT/"feature_names.json"), read(OUT/"class_mapping.json"))
    if (read(path) != plan or summary["plan"] != plan or not summary["ready"]
            or summary["invalid"] or summary["missing"] or summary["usable"] != 327
            or info["rgb_entries"] != 330 or len(rows) != 327 or set(manifest) != set(PARTS)):
        raise ValueError("Expected completed frozen THETIS 2026 forehand dataset")
    expected = {r["recording_id"]:r for r in rows}
    for part, count in zip(PARTS, (222,54,51)):
        if len(manifest[part]) != count:
            raise ValueError("Unexpected size for " + part)
        for item in manifest[part]:
            row = expected.get(item["recording_id"])
            if (not row or not item["usable"] or item["split"] != part or not item["checksum"]
                    or plan["participants"][row["participant"]] != part
                    or any(row[k] != item[k] for k in ("participant","expertise","original_label","git_blob"))):
                raise ValueError("Recording identity or split mismatch")
    actual = distribution([r for part in PARTS for r in manifest[part]])
    if actual != planned or actual != summary["split"] or not actual["complete"]:
        raise ValueError("Split differs from the frozen plan")
    for key, shape, kind in (("X",(51,44),"f"), ("y",(51,),"i"), ("feature_mask",(51,44),"b")):
        with (OUT/f"{key}_test.npy").open("rb") as f:
            if np.lib.format.read_magic(f) != (1,0):
                raise ValueError("Unexpected held-out header")
            dims, _, dtype = np.lib.format.read_array_header_1_0(f)
            if dims != shape or dtype.kind != kind or f.tell()+dtype.itemsize*np.prod(shape) != f.seek(0,2):
                raise ValueError("Invalid held-out structure")
    return manifest, plan, actual


def development():
    manifest, plan, split = inventory()
    fingerprint = sha256(json.dumps([plan, manifest, SCHEMA, TARGET], sort_keys=True).encode())
    batches = []
    audit = dict(revision=plan["revision"], split=split, missing={}, conditions={})
    for part in ("train", "validation"):
        batch = load_part(part, manifest[part])
        batches.append(batch)
        fingerprint.update(batch.X.tobytes())
        fingerprint.update(batch.y.tobytes())
        audit["missing"][part] = {k:int(n) for k,n in zip(SCHEMA,(~np.isfinite(batch.X)).sum(0)) if n}
        audit["conditions"][part] = {}
        for label, code in TARGET.items():
            group = batch.y == code
            stats = {name:float(np.nanmedian(batch.X[group, SCHEMA.index(name)]))
                     for name in ("duration_s","coverage")}
            for field in ("fps","invalid_fraction","pose_coverage"):
                stats[field] = float(np.median([r[field] for r in manifest[part] if r["expertise"] == label]))
            audit["conditions"][part][label] = stats
    audit["fingerprint"] = fingerprint.hexdigest()
    return *batches, audit
