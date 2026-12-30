"""Sources inform what to describe. None validate a technique threshold."""
from app.schemas.evaluation import Rule

VERSION = "1.0"
REFERENCES = {
    "R1": "https://www.jssm.org/jssm-12-225.xml-Fulltext",
    "R2": "https://pubmed.ncbi.nlm.nih.gov/24150143/",
    "R3": "https://www.jssm.org/jssm-09-643.xml-Fulltext",
    "R4": "https://doi.org/10.1371/journal.pone.0293917",
}
PRE, BACK, FORWARD, CONTACT, FOLLOW = (
    "preparation", "backswing", "forward_swing", "estimated_contact", "follow_through"
)
KNEES = "left_knee_flexion right_knee_flexion"
DEG = "degrees"
BODY = "torso lengths"
SPEED = "torso lengths/s"


def rule(code, name, phases, inputs, metric, unit, method, limitation, refs,
         extra="", heuristic=False):
    return Rule(
        rule_id=code, name=name, required_phases=phases, required_measurements=inputs.split(),
        category={"LB": "lower_body", "UB": "upper_body", "SW": "swing"}[code[:2]],
        metric=metric, unit=unit, description=f"{name} from reliable projected samples.",
        minimum_inputs=("Required intervals" if phases else "All available movement intervals")
        + " meeting the published policy. " + extra,
        interpretation=method, limitations=limitation, reference_ids=refs.split(),
        evidence_type="engineering_heuristic" if heuristic else "descriptive_measurement",
    )


RULES = [
    rule("LB01", "Preparation knee flexion", [PRE], KNEES, "paired_flexion", DEG,
         "Median bilateral mean and side ranges", "Pose depends on ball height.", "R2"),
    rule("LB02", "Take-back loading movement", [PRE, BACK], KNEES, "loading_change", DEG,
         "Backswing minus preparation median flexion", "Flexion does not measure load.", "R2"),
    rule("LB03", "Lower-body extension", [BACK, FORWARD], KNEES, "flexion_change", DEG,
         "Forward minus backswing median flexion", "No ground force estimate.", "R2"),
    rule("LB04", "Stance width", [], "stance_width_normalised", "stance_median", BODY,
         "Median and change by phase", "No preferred stance width.", "R1 R4"),
    rule("LB05", "Projected foot movement", [], "stance_width_normalised ankles hips",
         "ankle_excursion", BODY, "Largest robust phase excursion of either hip-relative ankle",
         "Camera movement and deliberate footwork can change this.", "R1 R4"),
    rule("LB06", "Knee difference", [], KNEES, "left_minus_right", DEG,
         "Median paired left minus right flexion", "Differences can be intentional.", "R2 R4"),
    rule("UB01", "Backswing elbow", [BACK], "playing_elbow_angle", "elbow_median", DEG,
         "Median, range and available reversal angle", "Grip and anatomy vary.", "R1"),
    rule("UB02", "Forward elbow movement", [FORWARD], "playing_elbow_angle", "elbow_change", DEG,
         "Late minus early median internal angle", "Both straight and bent arms occur.", "R1"),
    rule("UB03", "Contact-window elbow", [CONTACT], "playing_elbow_angle", "window_elbow", DEG,
         "Median and range over the event window", "Impact time is unknown.", "R1 R3"),
    rule("UB04", "Torso inclination", [], "torso_inclination", "inclination_median", DEG,
         "Signed phase medians and changes", "Screen inclination is not trunk rotation.", "R3 R4"),
    rule("UB05", "Shoulder tilt", [], "shoulder_tilt", "shoulder_median", DEG,
         "Signed phase medians and changes", "No axial rotation estimate.", "R3 R4"),
    rule("UB06", "Hip tilt", [], "hip_tilt", "hip_median", DEG,
         "Signed phase medians and changes", "No kinetic-chain efficiency inference.", "R3 R4"),
    rule("SW01", "Take-back wrist displacement", [BACK], "relative_wrist", "net_displacement", BODY,
         "Distance between robust endpoint positions", "Projected displacement only.", "R1 R3"),
    rule("SW02", "Forward progression", [FORWARD], "relative_wrist", "forward_displacement", BODY,
         "Net displacement and net-to-path ratio", "Direction is camera dependent.", "R1 R3"),
    rule("SW03", "Wrist speed development", [FORWARD], "relative_speed", "speed_change", SPEED,
         "End minus start speed with peak timing and prominence", "Not racket speed.", "R3"),
    rule("SW04", "Projected acceleration", [FORWARD], "relative_speed", "speed_slope", "torso lengths/s^2",
         "Median of elapsed-time secants", "Noise can dominate derivatives.", "R1 R4",
         "Seven continuous samples over 150 ms or more, at most 60 ms apart.", True),
    rule("SW05", "Peak timing", [FORWARD, CONTACT], "playing_wrist_speed_px_s peak_wrist_speed",
         "peak_offset", "ms", "Saved peak time minus contact proxy time",
         "The two estimates share wrist signals.", "R3", "Both key frames required.", True),
    rule("SW06", "Post-window continuation", [FOLLOW, CONTACT], "relative_wrist",
         "continuation", BODY, "Displacement from the window end through the observed follow-through",
         "Arm wrap can continue beyond the projection.", "R1"),
    rule("SW07", "Speed after peak", [FOLLOW], "relative_speed peak_wrist_speed", "post_peak_change",
         SPEED, "Late speed minus early speed after the peak",
         "Physical deceleration is unconfirmed.", "R1 R3", "Saved peak required."),
    rule("SW08", "Swing continuity", [FORWARD], "relative_speed", "low_speed_duration", "ms",
         "Longest interior low-speed interval between sustained movements",
         "Low projected speed cannot establish hesitation.", "R1 R4", "Continuous samples.", True),
]
BY_ID = {rule.rule_id: rule for rule in RULES}
