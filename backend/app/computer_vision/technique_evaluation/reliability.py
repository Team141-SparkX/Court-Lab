"""Evidence gates are engineering safeguards. They never grade a player."""
import numpy as np

from app.schemas.evaluation import Finding
from .rules import BY_ID, CONTACT


class Unavailable(Exception):
    """A rule lacks support even though its source files are well formed."""


def empty(rule, reason, status="not_applicable"):
    return Finding(
        rule_id=rule.rule_id, rule_version=rule.rule_version, category=rule.category,
        phases=rule.required_phases, metric=rule.metric, unit=rule.unit,
        evidence_type=rule.evidence_type, reference_ids=rule.reference_ids,
        status=status, observed_value=None, reliability=0, phase_reliability=0,
        measurement_reliability=0, valid_frame_count=0, measurement_coverage=0,
        interpolation_fraction=0, supporting_frames=[], warnings=[reason],
        observation="No observation. " + reason.replace("_", " ").capitalize() + ".",
    )


def assess(ctx, code, fields, calculate, *, keys=(), subset=None, continuous=False, context_only=()):
    rule = BY_ID[code]
    policy = ctx.policy
    phases = rule.required_phases or [k for k in ctx.windows if k != CONTACT]
    if not phases or any(k not in ctx.windows for k in phases):
        return empty(rule, "required_phase_missing")
    result = empty(rule, "insufficient_support", "insufficient_data")
    result.phases = phases
    flags, blocked, groups, requested = set(), set(), {}, []
    boundaries = [ctx.windows[k].reliability for k in phases]
    for key in keys:
        event = getattr(ctx.phase.keyframes, key)
        if event is None:
            blocked.add("missing_" + key)
        else:
            boundaries.append(event.reliability)
    if CONTACT in phases:
        flags.add("contact_proxy")
    if ctx.phase.status == "partial":
        flags.add("partial_timeline")
    if any(v < policy.min_phase_reliability for v in boundaries):
        blocked.add("low_phase_reliability")
    result.phase_reliability = min(boundaries)

    for phase in phases:
        if phase in context_only:
            continue
        ids = ctx.rows[phase]
        if subset is not None:
            ids = subset(phase, ids)
        requested.extend(ids)
        valid = ids[np.logical_and.reduce([np.isfinite(ctx.values[field][ids]) for field in fields])]
        groups[phase] = valid
        if any(field + "_wrap" in ctx.summaries[phase].warnings for field in fields):
            blocked.add("orientation_wrap")
        if len(valid) < policy.min_frames:
            blocked.add("too_few_samples")
        if not len(ids) or len(valid) < policy.min_coverage * len(ids):
            blocked.add("low_coverage")
        if not len(valid) or np.ptp(ctx.times[valid]) < policy.min_duration_ms:
            blocked.add("short_duration")
        if len(valid) < len(ids):
            flags.add("missing_observations")
        if len(valid) and (np.diff(ctx.times[valid]) > ctx.phase.rules.max_gap_ms).any():
            (blocked if continuous else flags).add("time_gap")
        if continuous and len(valid) and (np.diff(valid) > 1).any():
            blocked.add("tracking_gap")
    ids = np.unique(np.concatenate(list(groups.values())))
    all_ids = np.unique(np.asarray(requested, dtype=int))
    result.valid_frame_count = len(ids)
    result.measurement_coverage = len(ids) / max(1, len(all_ids))
    result.supporting_frames = [ctx.point(i) for i in ids]
    wrist = any(field.startswith(("wrist", "relative", "playing_wrist")) for field in fields)
    if wrist and len(all_ids):
        result.interpolation_fraction = float(ctx.bridged[all_ids].mean())
        if result.interpolation_fraction:
            flags.add("interpolation_nearby")
        if result.interpolation_fraction > policy.max_interpolation:
            blocked.add("excess_interpolation")
    if len(ids):
        q = np.minimum.reduce([ctx.quality[f][ids] for f in fields])
        result.measurement_reliability = float(np.percentile(q, 25))
        if result.measurement_reliability < 0.8:
            flags.add("weak_landmarks")
        if ctx.projection[ids].any():
            flags.add("projection_caution")
        for field in fields:
            for g in groups.values():
                if len(g) >= 5:
                    x = ctx.values[field][g]
                    spread = np.percentile(x, 90) - np.percentile(x, 10)
                    if np.ptp(x) > max(1e-6, 2.5 * spread):
                        flags.add("variable_signal")
    if not blocked:
        try:
            value, details, text = calculate(groups, flags)
        except Unavailable as error:
            blocked.add(str(error))
    result.warnings = sorted(flags | blocked)
    if blocked:
        result.observation = "Insufficient evidence. " + ", ".join(sorted(blocked)).replace("_", " ") + "."
        return result
    if "reversal_reliability" in details:
        result.phase_reliability = min(result.phase_reliability, details["reversal_reliability"])
    count_factor = min(1, min(map(len, groups.values())) / 6)
    base = min(result.phase_reliability, result.measurement_reliability,
               result.measurement_coverage, count_factor)
    factors = {"projection_caution": 0.9, "variable_signal": 0.85, "time_gap": 0.8,
               "abrupt_speed_peak": 0.8, "truncated_follow_through": 0.8}
    result.reliability = float(base * (1 - result.interpolation_fraction)
                               * np.prod([factors[k] for k in factors if k in flags]))
    result.observed_value = float(value)
    result.details = {name: float(v) for name, v in details.items()}
    result.observation = text
    result.status = "neutral_observation"
    return Finding.model_validate(result.model_dump())


def direction(change, tolerance, positive, negative):
    if abs(change) <= tolerance:
        return "changed little"
    return positive if change > 0 else negative
