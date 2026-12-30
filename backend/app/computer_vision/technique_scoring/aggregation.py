from math import fsum

from app.schemas.scoring import CategoryResult


def mean(pairs):
    pairs = list(pairs)
    # Clamp roundoff to the convex hull.
    values = [v for v, _ in pairs]
    maximum = max(w for _, w in pairs)
    weights = [w / maximum for _, w in pairs]
    result = fsum(v * w for v, w in zip(values, weights)) / fsum(weights)
    return min(max(values), max(min(values), result))


def aggregate(policy, expected, comparisons):
    categories = []
    for key in policy.weights:
        planned = expected[key]
        used = [m for m in comparisons if m.category == key]
        total = fsum(planned.values())
        coverage = fsum(planned[m.rule_id] for m in used) / total if total else 0
        reason = None
        if not planned:
            reason = "unsupported_category"
        elif len(used) < policy.min_category_metrics or coverage < policy.category_coverage:
            reason = "insufficient_category_support"
        similarity = mean((m.similarity, m.effective_weight) for m in used) if not reason else None
        reliability = mean((m.reliability, planned[m.rule_id]) for m in used) if used else None
        categories.append(CategoryResult(category=key, similarity=similarity, reliability=reliability,
                                         expected=len(planned), scored=len(used), coverage=coverage,
                                         reason=reason))
    coverage = min(1.0, fsum(policy.weights[c.category] * c.coverage for c in categories))
    shown = [c for c in categories if c.similarity is not None]
    visible = fsum(policy.weights[c.category] * c.coverage for c in shown)
    if (len(shown) < policy.min_categories or sum(c.scored for c in shown) < policy.min_metrics
            or visible < policy.overall_coverage):
        return categories, coverage, None, None
    # Reliability has already affected the within-category mix.
    score = mean((c.similarity, policy.weights[c.category]) for c in shown)
    reliability = mean((c.reliability, policy.weights[c.category]) for c in shown)
    return categories, coverage, score, reliability
