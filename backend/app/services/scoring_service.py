from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from fastapi import HTTPException

from app.computer_vision.technique_scoring import registry, scorer
from app.core.config import Settings
from app.schemas.scoring import ScoreRequest, ScoreResult
from app.services import evaluation_service, reference_profile_service


@contextmanager
def storage_errors():
    try:
        yield
    except (OSError, ValueError, OverflowError):
        raise HTTPException(500, "Invalid score data or storage failure.") from None


def location(settings, uid, hand, profile_id):
    root = settings.score_output_dir
    folder = root / str(uid)
    if folder.is_symlink() or folder.resolve().parent != root or hand not in ("left", "right"):
        raise ValueError("Unsafe folder")
    # Keep profile IDs out of filenames, including Windows device names.
    key = sha256(profile_id.encode()).hexdigest() if profile_id else "unselected"
    target = folder / f"{hand}-{key}.json"
    if target.is_symlink():
        raise ValueError("Unsafe score target")
    return target


def inputs(settings, uid, hand, profile_id):
    evaluation, fingerprint = evaluation_service.read_snapshot(uid, settings, hand)
    profile, digest = reference_profile_service.lookup(settings, profile_id)
    policy = settings.scoring_policy
    identity = dict(
        video_id=uid, handedness=evaluation.handedness,
        source_evaluation=fingerprint, source_measurement=evaluation.source_measurement,
        source_phase=evaluation.source_phase, source_profile=digest,
        reference_profile_id=profile_id, reference_profile_version=profile.profile_version if profile else None,
        algorithm_version=scorer.VERSION, registry_version=registry.VERSION,
        configuration_id=sha256(policy.model_dump_json().encode()).hexdigest(),
    )
    return evaluation, profile, identity


def generate(uid: UUID, settings: Settings, request: ScoreRequest) -> ScoreResult:
    with storage_errors():
        pid = request.reference_profile_id
        evaluation, profile, identity = inputs(settings, uid, request.handedness, pid)
        result = ScoreResult(**identity, request=request, created_at=datetime.now(timezone.utc),
                             **scorer.score(evaluation, profile, request, settings.scoring_policy))
        path = location(settings, uid, evaluation.handedness, pid)
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                suffix=".tmp", delete_on_close=False) as output:
            output.write(result.model_dump_json())
            output.close()
            if inputs(settings, uid, evaluation.handedness, pid)[2] != identity:
                raise HTTPException(409, "Scoring inputs changed during generation.")
            Path(output.name).replace(path)
        return result


def read(uid, settings, hand, profile_id):
    with storage_errors():
        _, _, identity = inputs(settings, uid, hand, profile_id)
        path = location(settings, uid, identity["handedness"], profile_id)
        if not path.is_file():
            raise HTTPException(404, "Score result not found.")
        result = ScoreResult.model_validate_json(path.read_bytes(), strict=True)
        if any(getattr(result, k) != v for k, v in identity.items()):
            raise HTTPException(409, "Stale score result. Generate a new comparison.")
        return result
