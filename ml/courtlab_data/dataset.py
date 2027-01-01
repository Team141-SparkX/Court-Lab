"""Pinned public Git metadata. All local paths and source URLs are reconstructed."""
from collections import Counter, defaultdict
import hashlib
import json
import re
import time
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

from . import ROOT

CONFIG = json.loads((ROOT / "config/dataset_config.json").read_text())
DATA = ROOT / "data"
REPORTS = ROOT / "artifacts/reports"
MANIFEST = DATA / "manifests/pilot.json"
REPO = "THETIS-dataset/dataset"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, delete_on_close=False, encoding="utf8") as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.close()
        Path(f.name).replace(path)


def record(filename, size, sha):
    match = re.fullmatch(r"p([1-9]\d?)_([a-z0-9]+)_s([1-3])\.avi", filename)
    if not match or int(match[1]) > 55 or match[2] not in CONFIG["folders"]:
        raise ValueError("Invalid participant, action or repetition")
    if type(size) is not int or size <= 0 or not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("Invalid Git file metadata")
    actor, label, repeat = match.groups()
    folder = CONFIG["folders"][label]
    if not re.fullmatch("[a-z0-9_]+", folder) or not re.fullmatch("[a-f0-9]{40}", CONFIG["revision"]):
        raise ValueError("Invalid directory or revision")
    relative = f"VIDEO_RGB/{folder}/{filename}"
    url = f"https://raw.githubusercontent.com/{REPO}/{CONFIG['revision']}/{relative}"
    return dict(recording_id=filename[:-4], filename=filename, participant="p"+actor,
                expertise="beginner" if int(actor) <= 31 else "expert", original_label=label,
                stroke=CONFIG["classes"][label], repetition=int(repeat), bytes=size,
                git_blob=sha, source_url=url, path="raw/"+relative, checksum=None,
                download="pending", validation="pending")


def validate_manifest(rows):
    seen = set()
    for row in rows:
        base = record(row["filename"], row["bytes"], row["git_blob"])
        if any(row.get(k) != v for k, v in base.items() if k not in ("download", "validation", "checksum")):
            raise ValueError("Manifest identity mismatch")
        if row["recording_id"] in seen:
            raise ValueError("Duplicate recording ID")
        seen.add(row["recording_id"])
    return rows


def destination(row, root=DATA):
    validate_manifest([row])
    path = root / row["path"]
    if path.resolve() != path.absolute() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Unsafe destination")
    return path


def catalog(refresh=False):
    cache = DATA / "manifests/catalog.json"
    if refresh:
        entries = []
        for label, folder in CONFIG["folders"].items():
            url = f"https://api.github.com/repos/{REPO}/contents/VIDEO_RGB/{folder}?ref={CONFIG['revision']}"
            with urlopen(url, timeout=30) as response:
                for item in json.load(response):
                    entry = [item["name"], item["size"], item["sha"]]
                    if item["type"] != "file" or record(*entry)["original_label"] != label:
                        raise ValueError("Unexpected RGB metadata")
                    entries.append(entry)
        validate_manifest([record(*e) for e in entries])
        write(cache, entries)
    pilot = json.loads((ROOT / "config/pilot.json").read_text())
    entries = json.loads(cache.read_text()) if cache.exists() else pilot
    priority = {x[0]: i for i, x in enumerate(pilot)}
    entries.sort(key=lambda x: (priority.get(x[0], len(priority)), x[0]))
    return validate_manifest([record(*e) for e in entries])


def inventory(rows):
    blobs = defaultdict(list)
    for row in rows:
        blobs[row["git_blob"]].append(row["filename"])
    return dict(revision=CONFIG["revision"], rgb_entries=len(rows), unique_blobs=len(blobs),
                duplicate_groups=[names for names in blobs.values() if len(names) > 1],
                total_bytes=sum(r["bytes"] for r in rows),
                labels=Counter(r["original_label"] for r in rows),
                players=Counter(r["participant"] for r in rows),
                expertise=Counter(r["expertise"] for r in rows))


def select(rows, labels=None, participants=None, expertise=None, limit=24):
    if not 1 <= limit <= 24:
        raise ValueError("This pilot is limited to 24 recordings")
    if not (labels or participants or expertise):
        return rows[:limit]
    groups = defaultdict(list)
    for row in rows:
        if ((not labels or row["original_label"] in labels)
                and (not participants or row["participant"] in participants)
                and (not expertise or row["expertise"] == expertise)):
            groups[row["participant"]].append(row)
    # Cycle through participants before selecting a second recording from anyone.
    return [items[i] for i in range(limit) for items in groups.values() if i < len(items)][:limit]


def verify(path, row):
    if path.stat().st_size != row["bytes"]:
        raise ValueError("Unexpected recording length")
    git = hashlib.sha1(f"blob {row['bytes']}\0".encode(), usedforsecurity=False)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        if f.read(50).startswith(b"version https://git-lfs"):
            raise ValueError("Git LFS pointer")
        f.seek(0)
        for chunk in iter(lambda: f.read(1024 * 256), b""):
            git.update(chunk)
            digest.update(chunk)
    if git.hexdigest() != row["git_blob"]:
        raise ValueError("Git blob mismatch")
    return digest.hexdigest()


def download(row, root=DATA, attempts=3):
    path = destination(row, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".avi.part")
    if part.is_symlink() or (part.exists() and part.stat().st_nlink != 1):
        raise ValueError("Unsafe partial file")
    if path.exists():
        return verify(path, row)
    for attempt in range(attempts):
        try:
            offset = part.stat().st_size if part.exists() else 0
            if offset >= row["bytes"]:
                if offset == row["bytes"]:
                    try:
                        digest = verify(part, row)
                    except ValueError:
                        offset = 0
                    else:
                        part.replace(path)
                        return digest
                offset = 0
            req = Request(row["source_url"], headers={"Range": f"bytes={offset}-"} if offset else {})
            with urlopen(req, timeout=30) as response:
                if response.status == 206:
                    if not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                        raise ValueError("Unexpected partial response")
                elif response.status == 200:
                    offset = 0
                else:
                    raise ValueError("Unexpected HTTP response")
                with part.open("ab" if offset else "wb") as out:
                    for chunk in iter(lambda: response.read(262144), b""):
                        if out.tell() + len(chunk) > row["bytes"]:
                            raise ValueError("Oversized response")
                        out.write(chunk)
            digest = verify(part, row)
            part.replace(path)
            return digest
        except (OSError, HTTPException, ValueError):
            if attempt + 1 == attempts:
                raise
            time.sleep(2 ** attempt)


def acquire(rows, manifest=MANIFEST):
    for i, row in enumerate(rows, 1):
        print(f"{i}/{len(rows)} {row['filename']}", flush=True)
        try:
            row["checksum"] = download(row)
            row["download"] = "complete"
        except (OSError, HTTPException, ValueError) as error:
            row.update(download="failed", error=str(error))
            print(error)
        write(manifest, rows)
    return all(r["download"] == "complete" for r in rows)
