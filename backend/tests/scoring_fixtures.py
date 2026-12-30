"""Invented distributions for engineering tests only. Never imported by the application."""
from app.computer_vision.technique_evaluation.rules import BY_ID
from app.schemas.reference_profile import ReferenceProfile
from app.schemas.scoring import ScoreRequest

REQUEST = ScoreRequest(reference_profile_id="fixture", camera="side", conditions="fixed_full_body")


def synthetic():
    metrics = []
    for code, centre, spread in [
        ("LB01", 25, 10), ("LB03", 0, 10), ("LB05", 0.5, 0.2), ("UB01", 100, 10),
        ("UB02", -10, 10), ("SW01", 1, 0.25), ("SW02", 1, 0.25), ("SW06", 0.5, 0.1),
    ]:
        rule = BY_ID[code]
        metrics.append(dict(
            rule_id=code, rule_version="1.0", metric=rule.metric, unit=rule.unit,
            phases=rule.required_phases or ["backswing", "forward_swing", "follow_through"],
            median=centre, q1=centre-spread, q3=centre+spread, mad=spread,
            resolution=0.01, sample_count=10, reliability=0.8, method="median", weight=1,
            provenance="invented engineering example",
        ))
    return ReferenceProfile(
        profile_id="fixture", profile_version="1.0.0", schema_version=1,
        stroke="forehand", handedness="right", camera="side", conditions="fixed_full_body",
        source_type="synthetic_test", recording_count=10, player_count=4, coach_reviewed=False,
        validation="experimental", supported_rule_ids=[m["rule_id"] for m in metrics],
        name="SYNTHETIC REFERENCE - ENGINEERING TEST ONLY", created_at="2026-01-01T00:00:00Z",
        description="Engineering example only", provenance="No real players",
        limitations=["No interpretation outside tests"], evaluation_algorithm="projected-motion-v1",
        phase_algorithm="forehand-2d-v1", measurement_algorithm="courtlab-measurement-schema-1",
        rule_registry="1.0", normalisation="court-2d-torso-v1", metrics=metrics,
    )
