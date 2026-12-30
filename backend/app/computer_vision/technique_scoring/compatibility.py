from app.computer_vision.technique_evaluation import evaluator, rules
from .registry import MEASUREMENT, NORMALISATION


def mismatch(evaluation, profile, request):
    for key in ("camera", "conditions", "style"):
        expected = getattr(profile, key)
        if expected and not getattr(request, key):
            return "unknown_" + key
        if expected and expected != getattr(request, key):
            return "incompatible_" + key
    if profile.handedness != evaluation.handedness:
        return "incompatible_handedness"
    if profile.normalisation != NORMALISATION:
        return "incompatible_normalisation"
    if (profile.evaluation_algorithm != evaluation.algorithm_version
            or evaluation.algorithm_version != evaluator.VERSION
            or profile.phase_algorithm != evaluation.phase_algorithm
            or profile.rule_registry != evaluation.registry_version
            or evaluation.registry_version != rules.VERSION
            or profile.measurement_algorithm != MEASUREMENT or evaluation.measurement_schema != 1):
        return "incompatible_algorithm"
    return None


def exclusion(rule, finding, ref, profile, policy):
    if (finding.metric != ref.metric or finding.unit != ref.unit
            or ref.rule_version != finding.rule_version
            or ref.rule_version != rules.BY_ID[rule.rule_id].rule_version):
        return "incompatible_definition"
    if finding.status in ("not_applicable", "insufficient_data") or finding.observed_value is None:
        return "measurement_unavailable"
    if ref.phases != finding.phases:
        return "incompatible_phase_support"
    if profile.conditions != "fixed_full_body" and rule.rule_id.startswith("LB"):
        return "lower_body_out_of_view"
    if ref.sample_count < policy.min_samples:
        return "insufficient_reference_samples"
    if profile.source_type != "personal_baseline" and profile.player_count < policy.min_players:
        return "insufficient_player_diversity"
    if ref.reliability < rule.min_reliability:
        return "low_reference_reliability"
    return measurement_exclusion(rule, finding, policy)


def measurement_exclusion(rule, finding, policy):
    if min(finding.reliability, finding.phase_reliability, finding.measurement_reliability,
           finding.measurement_coverage) < rule.min_reliability:
        return "low_measurement_reliability"
    if finding.interpolation_fraction > policy.max_interpolation:
        return "excess_interpolation"
    if "time_gap" in finding.warnings or "variable_signal" in finding.warnings:
        return "discontinuous_or_variable_signal"
    return None
