import json
from hashlib import sha256

from fastapi import HTTPException

from app.schemas.reference_profile import ReferenceProfile


def discover(settings):
    """Fail closed on ambiguous catalogs. No request-derived path components."""
    root = settings.reference_profile_dir
    found = {}
    try:
        if not root.exists():
            return found
        if root.is_symlink() or not root.is_dir() or root.resolve() != root:
            raise ValueError
        for path in sorted(root.glob("*.json")):
            if path.is_symlink() or not path.is_file() or path.resolve().parent != root:
                raise ValueError
            data = path.read_bytes()
            raw = json.loads(data)
            if not isinstance(raw, dict):
                raise ValueError
            if raw.get("source_type") == "synthetic_test":
                continue
            if "schema_version" in raw and raw["schema_version"] != 1:
                raise HTTPException(409, "Unsupported reference schema.")
            profile = ReferenceProfile.model_validate_json(data, strict=True)
            if profile.profile_id in found:
                raise HTTPException(409, "Duplicate reference profile ID.")
            found[profile.profile_id] = profile, sha256(data).hexdigest()
    except (OSError, ValueError, RecursionError):
        raise HTTPException(500, "Invalid reference profile catalog.") from None
    return found


def lookup(settings, profile_id):
    if profile_id is None:
        return None, None
    entry = discover(settings).get(profile_id)
    if entry is None:
        raise HTTPException(404, "Reference profile not found.")
    return entry
