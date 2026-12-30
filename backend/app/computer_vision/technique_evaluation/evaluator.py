from collections import Counter
from typing import get_args

from app.schemas.evaluation import RuleStatus, reliability_bin
from . import lower_body, swing, upper_body
from .features import build_context
from .reliability import empty
from .rules import RULES

VERSION = "projected-motion-v1"


def evaluate(source, record, phase, policy):
    ctx = build_context(source, record, phase, policy)
    if phase.status in ("no_swing_detected", "ambiguous", "insufficient_data"):
        results = [empty(r, phase.status, "insufficient_data") for r in RULES]
        status = phase.status
    else:
        results = lower_body.evaluate(ctx) + upper_body.evaluate(ctx) + swing.evaluate(ctx)
        status = "completed" if phase.status == "detected" else "partial"
    counts = Counter({name: 0 for name in get_args(RuleStatus)})
    counts.update(r.status for r in results)
    usable = [r for r in results if r.status not in ("not_applicable", "insufficient_data")]
    if status in ("completed", "partial") and len(usable) != len(RULES):
        status = "partial" if usable else "insufficient_data"
    distribution = Counter(low=0, moderate=0, high=0)
    for r in usable:
        distribution[reliability_bin(r.reliability)] += 1
    return dict(status=status, registered_rules=len(RULES), evaluated_rules=len(usable),
                unavailable_rules=len(results)-len(usable), counts=dict(counts),
                reliability_distribution=dict(distribution), warnings=[w.code for w in phase.warnings],
                results=results, phase_summaries=ctx.summaries)
