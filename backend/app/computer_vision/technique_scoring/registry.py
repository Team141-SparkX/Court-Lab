from app.computer_vision.technique_evaluation.rules import RULES as EVALUATION_RULES
from app.schemas.scoring import Rule

VERSION = "1.0.0"
NORMALISATION = "court-2d-torso-v1"
# Measurement records currently expose only schema 1. Do not infer future equivalence.
MEASUREMENT = "courtlab-measurement-schema-1"
CATEGORIES = {
    "LB01": "LOWER_BODY", "LB03": "LOWER_BODY", "LB05": "MOVEMENT_STABILITY",
    "UB01": "UPPER_BODY", "UB02": "UPPER_BODY",
    "SW01": "SWING_PROGRESSION", "SW02": "SWING_PROGRESSION", "SW06": "FOLLOW_THROUGH",
}
EXCLUDED = {
    "LB02": "shared_flexion_baselines", "LB04": "stance_projection",
    "LB06": "intentional_asymmetry", "UB03": "uncertain_contact",
    "UB04": "camera_inclination", "UB05": "camera_tilt", "UB06": "camera_tilt",
    "SW03": "speed_tracking_sensitivity", "SW04": "derivative_noise",
    "SW05": "circular_contact_proxy", "SW07": "shared_follow_motion",
    "SW08": "threshold_dependent_duration",
}
RULES = [
    Rule(rule_id=r.rule_id, rule_version=r.rule_version, metric=r.metric, unit=r.unit, category=CATEGORIES.get(r.rule_id),
         weight=1 if r.rule_id in CATEGORIES else 0, strategies=["median", "interval"]
         if r.rule_id in CATEGORIES else [], min_reliability=0.4,
         required_metadata=["handedness", "camera", "conditions", "phases", "style_if_specified"],
         eligible=r.rule_id in CATEGORIES, exclusion=EXCLUDED.get(r.rule_id), limitations=r.limitations)
    for r in EVALUATION_RULES
]
