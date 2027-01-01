from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from fastapi import HTTPException

from app.computer_vision.technique_evaluation import evaluator, rules
from app.core.config import Settings
from app.schemas.evaluation import Evaluation, Policy
from app.schemas.measurement import MeasurementRecord, MeasurementSource
from app.schemas.phase import Hand, PhaseResult
from app.services import phase_service


def policy_for(settings):
    return Policy(**{k: getattr(settings, "evaluation_" + k) for k in Policy.model_fields})


def configuration_id(policy):
    return sha256(policy.model_dump_json().encode()).hexdigest()


@contextmanager
def storage_errors():
    try:
        yield
    except HTTPException:
        raise
    except (ValueError, OSError, IndexError, KeyError, OverflowError, TypeError):
        raise HTTPException(500, "Invalid evaluation data or storage failure.") from None


def location(video_id, settings, hand):
    root = settings.evaluation_output_dir
    folder = root / str(video_id)
    if folder.is_symlink() or folder.resolve().parent != root or hand not in ("left", "right"):
        raise ValueError("Invalid evaluation location")
    path = folder / f"{hand}.json"
    if path.is_symlink():
        raise ValueError("Unsafe evaluation file")
    return path


def snapshot(video_id, settings, hand):
    pose, measurements, pose_id, measurement_id = phase_service.inputs(video_id, settings)
    side, phases = phase_service.phase_bytes(video_id, settings, hand)
    return side, (pose, measurements, phases), (pose_id, measurement_id, sha256(phases).hexdigest())


def generate(video_id: UUID, settings: Settings, hand: Hand | None) -> Evaluation:
    with storage_errors():
        side, data, identities = snapshot(video_id, settings, hand)
        pose_id, measurement_id, phase_id = identities
        source = MeasurementSource.model_validate_json(data[0], strict=True)
        record = MeasurementRecord.model_validate_json(data[1], strict=True)
        phase = PhaseResult.model_validate_json(data[2], strict=True)
        if phase.video_id != video_id or phase.handedness != side:
            raise ValueError("Unexpected phase identity")
        if record.source_fingerprint != pose_id:
            raise HTTPException(409, "Stale measurements. Refresh measurements and phases.")
        if (phase.source_pose != pose_id or phase.source_measurement != measurement_id
                or phase.algorithm_version != phase_service.VERSION):
            raise HTTPException(409, "Stale or unsupported phases. Refresh phases.")
        policy = policy_for(settings)
        result = Evaluation(
            **evaluator.evaluate(source, record, phase, policy),
            video_id=video_id, handedness=side, created_at=datetime.now(timezone.utc),
            schema_version=1, algorithm_version=evaluator.VERSION, registry_version=rules.VERSION,
            phase_algorithm=phase.algorithm_version, measurement_schema=record.schema_version,
            source_pose=pose_id, source_measurement=measurement_id, source_phase=phase_id,
            configuration_id=configuration_id(policy), policy=policy, video=phase.video,
            limitations=[*phase.limitations, "Projected motion cannot establish technique quality.",
                         "Projected follow-through may end before physical movement ends."],
        )
        path = location(video_id, settings, side)
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                suffix=".tmp", delete_on_close=False) as output:
            output.write(result.model_dump_json())
            output.close()
            if snapshot(video_id, settings, side)[2] != identities:
                raise HTTPException(409, "Inputs changed during evaluation. Retry.")
            Path(output.name).replace(path)
        return result


def read(video_id: UUID, settings: Settings, hand: Hand | None) -> Evaluation:
    return read_snapshot(video_id, settings, hand)[0]


def read_snapshot(video_id: UUID, settings: Settings, hand: Hand | None) -> tuple[Evaluation, str]:
    with storage_errors():
        choices = [s for s in ("left", "right") if hand in (None, s)
                   and location(video_id, settings, s).is_file()]
        if not choices:
            raise HTTPException(404, "Evaluation not found.")
        if len(choices) > 1:
            raise HTTPException(409, "Choose handedness=left or handedness=right.")
        side = choices[0]
        data = location(video_id, settings, side).read_bytes()
        result = Evaluation.model_validate_json(data, strict=True)
        if result.video_id != video_id or result.handedness != side:
            raise ValueError("Unexpected evaluation identity")
        identities = snapshot(video_id, settings, side)[2]
        if (identities != (result.source_pose, result.source_measurement, result.source_phase)
                or result.algorithm_version != evaluator.VERSION or result.registry_version != rules.VERSION
                or result.phase_algorithm != phase_service.VERSION or result.policy != policy_for(settings)
                or result.configuration_id != configuration_id(result.policy)):
            raise HTTPException(409, "Stale evaluation. Generate a new evaluation.")
        if [r.rule_id for r in result.results] != list(rules.BY_ID):
            raise ValueError("Unexpected rule list")
        return result, sha256(data).hexdigest()
