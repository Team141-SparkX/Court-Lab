"""Offline selection and frozen participant plan."""
from collections import Counter
import json
import shutil

from .dataset import CONFIG, DATA, REPORTS, ROOT, acquire, destination, inventory, record, validate_manifest, verify, write
from .splits import STYLES, assign, distribution

OUT = DATA / "processed/forehand"
REPORT = REPORTS / "forehand"
MANIFEST = DATA / "manifests/forehand.json"


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def unique(rows):
    blobs = {}
    for row in sorted(rows, key=lambda r: r["filename"]):
        if row["original_label"] not in STYLES:
            continue
        first = blobs.setdefault(row["git_blob"], row)
        if any(first[k] != row[k] for k in ("participant", "original_label", "bytes")):
            raise ValueError("Conflicting duplicate in catalogue")
    return list(blobs.values())


def selection(seed):
    catalog = validate_manifest([record(*e) for e in read(ROOT / "config/forehand.json")])
    rows = unique(catalog)
    frozen = read(ROOT / "config/pilot_reservations.json")
    for pid, part in read(DATA / "manifests/reserved.json", {}).items():
        if frozen.setdefault(pid, part) != part:
            raise ValueError("Conflicting pilot reservation")
    assignment = assign(rows, frozen, seed)
    plan = dict(seed=seed, revision=CONFIG["revision"], participants=assignment)
    path = DATA / "manifests/forehand_reserved.json"
    if read(path, plan) != plan:
        raise ValueError("Split differs from frozen forehand plan")
    planned = distribution([dict(r, split=assignment[r["participant"]], checksum=r["git_blob"]) for r in rows])
    return rows, plan, path, planned, inventory(catalog)


def budget(rows):
    reusable, errors = [], {}
    for row in rows:
        path = destination(row)
        if path.exists():
            try:
                verify(path, row)
                reusable.append(row)
            except (OSError, ValueError) as error:
                errors[row["filename"]] = str(error)
    return dict(unique_recordings=len(rows), unique_bytes=sum(r["bytes"] for r in rows),
                unique_styles=Counter(r["original_label"] for r in rows),
                unique_expertise=Counter(r["expertise"] for r in rows),
                reusable=len(reusable), remaining=len(rows)-len(reusable),
                remaining_bytes=sum(r["bytes"] for r in rows)-sum(r["bytes"] for r in reusable),
                disk_free_bytes=shutil.disk_usage(ROOT).free, integrity_errors=errors)


def run(args):
    if args.refresh or args.length < 2 or (args.dry_run and args.action != "download"):
        raise ValueError("Use the pinned forehand snapshot, length >= 2 and dry-run only for download")
    rows, plan, path, planned, info = selection(args.seed)
    if args.action == "verify":
        from .arrays import verify_arrays
        verify_arrays(OUT, rows, plan)
        print("Verified complete forehand arrays and participant reservations")
        return
    if args.action == "process":
        write(path, plan)
        from .prepare import process
        process(rows, plan, args.length)
        return
    summary = dict(selected=info["rgb_entries"], total_bytes=info["total_bytes"], styles=info["labels"],
                   expertise=info["expertise"], participants=len(info["players"]),
                   duplicates=info["duplicate_groups"], **budget(rows))
    print(json.dumps(summary, indent=2))
    write(REPORT / "plan.json", dict(summary=summary, split=planned, reservation=plan, manifest=rows))
    if args.action == "download" and not args.dry_run:
        if not acquire(rows, MANIFEST):
            raise SystemExit("Incomplete download. Check data/manifests/forehand.json and retry.")
