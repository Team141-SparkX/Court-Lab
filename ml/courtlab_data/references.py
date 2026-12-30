"""Compute only from reviewed training metadata. Never publish profiles."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from statistics import median

from app.computer_vision.phase_detection import detect_phases
from app.computer_vision.technique_evaluation import evaluator, rules
from app.computer_vision.technique_scoring import registry, scorer
from app.computer_vision.technique_scoring.compatibility import measurement_exclusion, mismatch
from app.computer_vision.technique_scoring.metric_scoring import compare, robust_statistics
from app.schemas.evaluation import Evaluation
from app.schemas.phase import PhaseResult, PhaseRules, VideoInfo
from app.schemas.reference_profile import Distribution, ReferenceProfile
from app.schemas.scoring import ScoreRequest
from app.services import evaluation_service, phase_service

from .dataset import CONFIG


def group(row, reviews):
    if row["original_label"] not in ("foreflat", "foreopen"):
        return None
    review = reviews.get(row["recording_id"], {})
    if (review.get("confirmed") is not True or not review.get("evidence")
            or review.get("checksum") != row["checksum"]):
        return None
    request = ScoreRequest(**{k: review.get(k) for k in ("handedness", "camera", "conditions")})
    if not all((request.handedness, request.camera, request.conditions)):
        return None
    return row["original_label"], request.handedness, request.camera, request.conditions


def eligible(row, partition, reviews):
    if partition == "test" or partition not in ("train", "validation"):
        return None
    if partition == "train" and row["expertise"] != "expert":
        return None
    return group(row, reviews)


def evaluate(source, record, hand, settings):
    phase_rules = PhaseRules(**{k: getattr(settings, "phase_"+k) for k in PhaseRules.model_fields})
    outcome = detect_phases(source, record, hand, phase_rules)
    now = datetime.now(timezone.utc)
    phase = PhaseResult(**outcome.model_dump(), schema_version=1, algorithm_version=phase_service.VERSION,
                        handedness=hand, video_id=source.video_id, analyzed_at=now,
                        source_pose=record.source_fingerprint,
                        source_measurement=sha256(record.model_dump_json().encode()).hexdigest(),
                        video=VideoInfo.model_validate(source, from_attributes=True),
                        rules=phase_rules, limitations=phase_service.LIMITATIONS)
    policy = evaluation_service.policy_for(settings)
    return Evaluation(**evaluator.evaluate(source, record, phase, policy),
                      video_id=source.video_id, handedness=hand, created_at=now,
                      schema_version=1, algorithm_version=evaluator.VERSION, registry_version=rules.VERSION,
                      phase_algorithm=phase.algorithm_version, measurement_schema=record.schema_version,
                      source_pose=phase.source_pose, source_measurement=phase.source_measurement,
                      source_phase=sha256(phase.model_dump_json().encode()).hexdigest(),
                      configuration_id=evaluation_service.configuration_id(policy), policy=policy,
                      video=phase.video, limitations=phase.limitations)


def balanced(samples):
    people = defaultdict(list)
    for person, value, coverage, reliability in samples:
        people[person].append((value, coverage, reliability))
    per_person = [[median(column) for column in zip(*rows)] for rows in people.values()]
    centre, q1, q3, mad = robust_statistics([v[0] for v in per_person])
    return dict(median=centre, q1=q1, q3=q3, iqr=q3-q1, mad=mad, participants=len(people),
                recordings=len(samples), coverage=median(v[1] for v in per_person),
                reliability=median(v[2] for v in per_person))


def build(key, training, policy, resolutions):
    label, hand, camera, conditions = key
    metrics, report = [], {}
    for rule in registry.RULES:
        code = rule.rule_id
        if not rule.eligible:
            report[code] = {"reason": rule.exclusion}
            continue
        groups = defaultdict(list)
        exclusions = Counter()
        for person, ev in training:
            finding = next(r for r in ev.results if r.rule_id == code)
            if ev.status not in ("completed", "partial") or finding.status != "neutral_observation":
                exclusions["unavailable"] += 1
                continue
            reason = measurement_exclusion(rule, finding, policy)
            if reason:
                exclusions[reason] += 1
                continue
            groups[tuple(finding.phases)].append((person, finding.observed_value,
                                                  finding.measurement_coverage, finding.reliability))
        phases, samples = max(groups.items(), key=lambda item: (
            len({s[0] for s in item[1]}), len(item[1]), item[0]), default=((), []))
        people = len({s[0] for s in samples})
        entry = report[code] = dict(recordings=len(samples), participants=people,
                                    other_phase_support=sum(map(len, groups.values()))-len(samples),
                                    exclusions=exclusions)
        entry["reasons"] = prerequisites(rule, len(samples), people, policy, resolutions)
        if exclusions:
            entry["reasons"].append("unreliable_measurements")
        if conditions != "fixed_full_body" and code.startswith("LB"):
            entry["reason"] = "lower_body_out_of_view"
            continue
        if len(samples) < policy.min_samples or people < max(2, policy.min_players):
            entry["reason"] = "insufficient_support"
            continue
        entry.update(balanced(samples))
        resolution = resolutions.get(code, {})
        if "missing_measurement_resolution" in entry["reasons"]:
            entry["reason"] = "missing_resolution_evidence"
            continue
        ref = Distribution(rule_id=code, rule_version=rule.rule_version, metric=rule.metric,
                           unit=rule.unit, phases=list(phases), method="median", weight=1,
                           resolution=resolution["value"], sample_count=len(samples),
                           provenance=f"THETIS {label}, {people} player medians. " + resolution["evidence"],
                           **{k: entry[k] for k in ("median", "q1", "q3", "mad", "reliability")})
        try:
            compare(ref.median, ref)
        except ValueError as error:
            entry["reason"] = str(error)
            continue
        metrics.append(ref)
    if not metrics:
        return None, report
    profile = ReferenceProfile(
        profile_id="thetis-"+"-".join(key), name="THETIS experimental " + label,
        profile_version="1.0.0", schema_version=1, created_at=datetime.now(timezone.utc),
        stroke="forehand", handedness=hand, camera=camera, conditions=conditions,
        style="flat" if label == "foreflat" else None, source_type="research_dataset",
        recording_count=len(training), player_count=len({p for p, _ in training}),
        coach_reviewed=False, validation="experimental", supported_rule_ids=[m.rule_id for m in metrics],
        description="Training partition expert group, equally weighted participant medians",
        provenance="THETIS VIDEO_RGB " + label + " " + CONFIG["revision"],
        limitations=["Indoor simulated strokes without ball", "Group label does not establish quality",
                     "Match original action label separately before comparison"],
        evaluation_algorithm=evaluator.VERSION, phase_algorithm=phase_service.VERSION,
        measurement_algorithm=registry.MEASUREMENT, rule_registry=rules.VERSION,
        normalisation=registry.NORMALISATION, metrics=metrics)
    return ReferenceProfile.model_validate_json(profile.model_dump_json(), strict=True), report


def verify_profile(profile, key, report, training, validation, policy):
    label, hand, camera, conditions = key
    request = ScoreRequest(handedness=hand, camera=camera, conditions=conditions,
                           style="flat" if label == "foreflat" else None, reference_profile_id=profile.profile_id)
    if set(p for p, _ in training) & set(p for p, _ in validation):
        raise ValueError("Held-out participant overlap")
    supported = set()
    for _, ev in training:
        if mismatch(ev, profile, request):
            raise ValueError("Incompatible reference")
        result = scorer.score(ev, profile, request, policy)
        supported.update(m.rule_id for m in result["metric_results"])
    for m in profile.metrics:
        if (m.rule_id not in supported or report[m.rule_id]["participants"] < policy.min_players
                or m.sample_count < policy.min_samples):
            raise ValueError("Unsupported reference distribution")
        compare(m.median, m)
    results = [scorer.score(ev, profile, request, policy) for _, ev in validation]
    values = [r["overall_similarity"] for r in results if r["overall_similarity"] is not None]
    return dict(validation_recordings=len(results), overall_similarities=values,
                median=median(values) if values else None,
                withheld=len(results)-len(values))


def exclusions(item, review, min_coverage=0.6):
    reasons = []
    hand = item.get("hand", {})
    if item["expertise"] != "expert":
        reasons.append("non_expert_participant")
    if item["split"] != "train":
        reasons.append("wrong_partition")
    if item["original_label"] not in ("foreflat", "foreopen"):
        reasons.append("unsupported_stroke")
    if hand.get("effective", "unknown") == "unknown":
        reasons.append("unknown_handedness")
    if not hand.get("confirmed"):
        reasons.append("unconfirmed_handedness")
    if not hand.get("reviewed"):
        reasons.append("missing_recording_review")
    if not hand.get("reviewed") or review.get("camera") not in ("front", "rear", "side", "oblique"):
        reasons.append("unknown_camera_perspective")
    if not hand.get("reviewed") or review.get("conditions") not in ("fixed_upper_body", "fixed_full_body"):
        reasons.append("unknown_recording_conditions")
    if not item["usable"] or item.get("pose_coverage", 0) < min_coverage:
        reasons.append("insufficient_pose_coverage")
    return reasons


def prerequisites(rule, samples, people, policy, resolutions):
    from math import isfinite
    reasons = []
    if samples < policy.min_samples:
        reasons.append("insufficient_reference_samples")
    if people < max(2, policy.min_players):
        reasons.append("insufficient_unique_participants")
    res = resolutions.get(rule.rule_id, {})
    if not isinstance(res, dict):
        return reasons + ["missing_measurement_resolution"]
    value = res.get("value")
    if (not res.get("evidence") or res.get("unit") != rule.unit
            or type(value) not in (float, int) or not isfinite(value) or value <= 0):
        reasons.append("missing_measurement_resolution")
    return reasons
