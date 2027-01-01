"""Aligned numeric exports. Only the training partition supplies exploratory statistics."""
import numpy as np

from .dataset import write
from .features import SCHEMA
from .forehand import read
from .splits import PARTS, TARGET, distribution


def columns(exclude=()):
    if set(exclude)-set(SCHEMA):
        raise ValueError("Unknown feature")
    return [i for i, name in enumerate(SCHEMA) if name not in exclude]


def layout(length):
    points = (length, 33)
    return dict(X=("features", (len(SCHEMA),), float), feature_mask=("feature_mask", (len(SCHEMA),), bool),
                sequences=("xy", (*points, 2), float), mask=("mask", points, bool),
                confidence=("confidence", points, float), interpolated=("interpolated", points, bool),
                times=("times", (length,), float), y=(None, (), np.int64))


def populate(out, part, items, length, check=False):
    arrays = {}
    for key, (_, shape, dtype) in layout(length).items():
        path = out / f"{key}_{part}.npy"
        dims = (len(items), *shape)
        if check:
            arr = np.load(path, mmap_mode="r", allow_pickle=False)
            if arr.shape != dims or arr.dtype != dtype:
                raise ValueError(f"Invalid {key} dimensions or dtype")
        elif items:
            arr = np.lib.format.open_memmap(path, mode="w+", dtype=dtype, shape=dims)
        else:
            arr = np.empty(dims, dtype)
            np.save(path, arr)
        arrays[key] = arr
    for i, item in enumerate(items):
        with np.load(out / (item["recording_id"]+".npz"), allow_pickle=False) as data:
            if (data["checksum"].item() != item["checksum"]
                    or not np.array_equal(data["mask"], np.isfinite(data["xy"]).all(axis=2))
                    or not np.array_equal(data["feature_mask"], np.isfinite(data["features"]))
                    or not data["mask"].any() or not data["feature_mask"][2:].any()):
                raise ValueError("Invalid source or masks")
            for key, (field, shape, _) in layout(length).items():
                value = data[field] if field else np.int64(TARGET[item["expertise"]])
                if value.shape != shape:
                    raise ValueError("Unexpected sample shape")
                if check:
                    if not np.array_equal(value, arrays[key][i], equal_nan=True):
                        raise ValueError(f"Misaligned {key} row {i}")
                else:
                    arrays[key][i] = value
    if part == "train" and not check:
        stats = {}
        for name, col in zip(SCHEMA, arrays["X"].T):
            finite = col[np.isfinite(col)]
            stats[name] = dict(missing=int(np.isnan(col).sum()), nonfinite=int((~np.isfinite(col)).sum()),
                               constant=bool(len(finite) and np.ptp(finite) == 0))
        return stats


def export(out, entries, plan, length, expected):
    usable = [r for r in entries if r["usable"]]
    split = distribution(usable)
    manifest = {}
    for part in PARTS:
        items = manifest[part] = [r for r in usable if r["split"] == part]
        stats = populate(out, part, items, length)
        if part == "train":
            quality = stats
    write(out/"split_manifest.json", manifest)
    write(out/"feature_names.json", SCHEMA)
    write(out/"class_mapping.json", TARGET)
    summary = dict(plan=plan, length=length, split=split, expected=expected, usable=len(usable),
                   invalid=len(entries)-len(usable), missing=expected-len(entries),
                   feature_dimensions=[len(usable), len(SCHEMA)], training_features=quality,
                   confounders=["duration_s", "coverage", "fps", "visibility", "tracking quality"],
                   ready=len(usable) == expected and split["complete"])
    write(out/"dataset_summary.json", summary)
    return summary


def verify_arrays(out, rows, plan):
    summary = read(out/"dataset_summary.json", {})
    if "plan" not in summary:
        raise ValueError(f"Incomplete dataset ({summary.get('usable', 0)}/{len(rows)} usable)")
    if (summary["plan"] != plan or read(out/"feature_names.json") != SCHEMA
            or read(out/"class_mapping.json") != TARGET):
        raise ValueError("Schema or reservation mismatch")
    manifest = read(out/"split_manifest.json")
    expected = {r["recording_id"]: r for r in rows}
    actual = []
    for part in PARTS:
        for item in manifest[part]:
            row = expected.get(item["recording_id"])
            if (not row or item["split"] != part or plan["participants"][row["participant"]] != part
                    or any(row[k] != item[k] for k in ("participant", "expertise", "original_label", "git_blob"))):
                raise ValueError("Invalid metadata alignment")
            actual.append(item)
        populate(out, part, manifest[part], summary["length"], True)
    split = distribution(actual)
    if not summary.get("ready") or len(actual) != len(rows) or not split["complete"]:
        raise ValueError(f"Incomplete dataset ({len(actual)}/{len(rows)} usable). See dataset_summary.json")
    if split != summary["split"]:
        raise ValueError("Unexpected split distribution")
