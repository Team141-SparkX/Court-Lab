from app.schemas.scoring import Comparison, Exclusion, WarningItem
from .aggregation import aggregate
from .compatibility import exclusion, mismatch
from .metric_scoring import Unsupported, compare
from .registry import CATEGORIES, RULES

VERSION = "1.0.0"


def score(evaluation, profile, request, policy):
    findings = {r.rule_id: r for r in evaluation.results}
    references = {m.rule_id: m for m in profile.metrics} if profile else {}
    expected = {c: {} for c in policy.weights}
    comparisons, excluded, warnings = [], [], []
    status = None
    problem = None
    if profile is None:
        status, problem = "reference_required", "reference_profile_required"
        warnings.append(WarningItem(code=problem, message="Select a compatible reference profile."))
    elif evaluation.status not in ("completed", "partial"):
        status = evaluation.status if evaluation.status in (
            "ambiguous", "no_swing_detected", "insufficient_data") else "unsupported_analysis"
        problem = status
    else:
        problem = mismatch(evaluation, profile, request)
        if problem:
            status = "incompatible_reference"
    if problem and not warnings:
        warnings.append(WarningItem(code=problem, message="Analysis or reference is incompatible."))
    if evaluation.status == "partial":
        warnings.append(WarningItem(code="partial_evaluation", message="Source phase evidence is incomplete."))
    if profile and profile.validation != "validated":
        warnings.append(WarningItem(code="unvalidated_reference", message="Reference has no validated status."))
    if profile and profile.source_type == "synthetic_test":
        warnings.append(WarningItem(code="synthetic_test", message="SYNTHETIC REFERENCE - ENGINEERING TEST ONLY"))
    for rule in RULES:
        code = rule.rule_id
        ref, finding = references.get(code), findings.get(code)
        if rule.eligible and ref:
            expected[rule.category][code] = rule.weight * ref.weight
        reason = rule.exclusion or problem
        if not reason:
            if not ref:
                reason = "reference_metric_missing"
            elif not finding:
                reason = "measurement_missing"
            else:
                reason = exclusion(rule, finding, ref, profile, policy)
        if not reason:
            try:
                result = compare(finding.observed_value, ref)
            except Unsupported as error:
                reason = str(error)
        if reason:
            excluded.append(Exclusion(rule_id=code, reason=reason))
            continue
        reliability = min(finding.reliability, ref.reliability)
        comparisons.append(Comparison(
            **result, rule_id=code, metric=rule.metric, unit=rule.unit, category=rule.category,
            player_value=finding.observed_value, reference_median=ref.median,
            lower=ref.lower, upper=ref.upper, method=ref.method, reliability=reliability,
            effective_weight=expected[rule.category][code] * reliability,
            supporting_frames=finding.supporting_frames, limitations=rule.limitations,
        ))
    categories, coverage, similarity, reliability = [], 0, None, None
    if status is None:
        categories, coverage, similarity, reliability = aggregate(policy, expected, comparisons)
        status = "partial"
        if not comparisons:
            status = "insufficient_data"
            reasons = [e.reason for e in excluded if e.rule_id in references and e.rule_id in CATEGORIES]
            if not reasons or all(reason.startswith("incompatible") for reason in reasons):
                status = "incompatible_reference"
        elif (similarity is not None and evaluation.status == "completed"
              and all(c.similarity is not None and c.coverage == 1 for c in categories)):
            status = "completed"
        if similarity is None:
            warnings.append(WarningItem(code="overall_withheld",
                                        message="Insufficient comparable coverage or diversity."))
    return dict(status=status, categories=categories, weighted_coverage=coverage,
                overall_similarity=similarity, overall_reliability=reliability,
                registered_metric_count=len(RULES), reference_supported_metric_count=len(references),
                eligible_metric_count=len(comparisons), scored_metric_count=len(comparisons),
                excluded_metric_count=len(excluded), warnings=warnings,
                metric_results=comparisons, excluded_metrics=excluded)
