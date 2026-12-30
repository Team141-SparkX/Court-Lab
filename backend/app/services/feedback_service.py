"""Describe saved evidence only. No classifier or comparison score enters this module."""
from app.computer_vision.technique_evaluation.rules import BY_ID
from app.schemas.analysis import Feedback, Observation, Practice


def activity(key, name, purpose, steps, category, codes):
    return Practice(id=key, name=name, purpose=purpose, steps=steps, category=category, rules=codes.split())


LIBRARY = [
    activity("ready","Ready position","Notice how your knees move before the swing.",
             ["Pause in your ready position.", "Slowly begin a forehand and watch your knees."],
             "lower_body","LB01 LB02 LB03"),
    activity("feet","Controlled footwork","Notice changes in foot spacing.",
             ["Mark a starting spot.", "Shadow a forehand and compare where each foot finishes."],
             "lower_body","LB04 LB05 LB06"),
    activity("arm","Slow forehands","See how your playing arm changes shape.",
             ["Make a slow swing without a ball.", "Compare your elbow at the start and end of the forward swing."],
             "upper_body","UB01 UB02 UB03"),
    activity("balance","Balance awareness","Observe your body position from a fixed view.",
             ["Record a comfortable shadow swing.", "Pause the replay and compare your shoulders and hips."],
             "upper_body","UB04 UB05 UB06"),
    activity("shadow","Shadow forehands","Trace the path of your playing hand.",
             ["Swing slowly without a ball.", "Watch where your hand changes direction on replay."],
             "swing","SW01 SW02"),
    activity("rhythm","Swing rhythm","Notice how the pace changes.",
             ["Make a few comfortable swings.", "Compare the timing of the take-back and forward movement."],
             "swing","SW03 SW04 SW05 SW08"),
    activity("finish","Follow-through observation","Compare the ends of your swings.",
             ["Record one forehand at a time.", "Pause each replay as the playing hand settles."],
             "follow_through","SW06 SW07"),
]

# Signed values use the evaluator's screen coordinates and its original units.
TEXT = {
    "LB01": "Your typical knee bend in preparation was {v}.",
    "LB02": "Your knee bend changed by {v} from preparation to the backswing.",
    "LB03": "Your knee bend changed by {v} from backswing to forward swing.",
    "LB04": "Your typical ankle spacing was {v}.",
    "LB05": "The largest ankle shift relative to your hips was {v}.",
    "LB06": "The typical difference in knee bend (left minus right) was {v}.",
    "UB01": "Your playing elbow angle was typically {v} during the backswing.",
    "UB02": "Your playing elbow angle changed by {v} during the forward swing.",
    "UB03": "Your typical elbow angle around estimated contact was {v}.",
    "UB04": "Your typical torso lean in this view was {v}.",
    "UB05": "Your shoulder line tilted by a typical {v} in this view.",
    "UB06": "Your hip line tilted by a typical {v} in this view.",
    "SW01": "Your wrist moved a net {v} relative to your torso during the backswing.",
    "SW02": "Your wrist moved a net {v} relative to your torso during the forward swing.",
    "SW03": "Your wrist speed changed by {v} across the forward swing.",
    "SW04": "Your estimated wrist acceleration was {v} during the forward swing.",
    "SW05": "Peak wrist speed occurred {v} from estimated contact (negative means earlier).",
    "SW06": "Your wrist moved a net {v} after the estimated contact window.",
    "SW07": "Your wrist speed changed by {v} after the peak.",
    "SW08": "The longest detected slow interval inside your forward swing was {v}.",
}


EXPLANATIONS = {
    "UB02": "This compares your arm position early and late in the forward swing. Arm bend varies between players.",
    "LB06": "The two knees can bend differently as you move. This alone does not show a fault.",
    "SW02": "This compares the start and end of your hand movement relative to your body in this camera view.",
    "SW05": "Both timings come from wrist movement. The camera cannot confirm ball contact.",
    "SW06": "Your hand may continue around your body beyond what this view shows.",
}


def describe(f, tolerance):
    code, value = f.rule_id, f.observed_value
    rule = BY_ID[code]
    display = f"{value:.1f} degrees" if f.unit == "degrees" else f"{value:.2f} {f.unit}"
    text = TEXT[code].format(v=display)
    if code == "UB02" and abs(value) > tolerance:
        verb = "bent" if value < 0 else "straightened"
        text = f"Your playing elbow {verb} by about {abs(value):.0f} degrees during the forward swing."
    if code == "LB06" and abs(value) > tolerance:
        side = "left" if value > 0 else "right"
        text = f"Your {side} knee was typically bent about {abs(value):.0f} degrees more than the other knee."
    if code in ("SW01", "SW02", "SW06"):
        when = {"SW01":"during the backswing", "SW02":"during the forward swing",
                "SW06":"after the estimated contact window"}[code]
        text = f"Your wrist shifted by about {value:.2f} torso lengths {when}."
    if code == "SW08" and value == 0:
        text = "No sustained slow interval was detected inside your forward swing."
    frames = sorted(f.supporting_frames, key=lambda b: b.frame_index)
    return Observation(id=code, category="follow_through" if code in ("SW06","SW07") else rule.category,
                       title=rule.name, observation=text, phases=f.phases,
                       explanation=EXPLANATIONS.get(code, rule.limitations),
                       start=frames[0], end=frames[-1], reliability=f.reliability, metric=f.metric,
                       value=value, unit=f.unit, warnings=f.warnings)


def build(ev):
    cards, withheld, tips = [], {}, []
    for f in ev.results:
        if (ev.status not in ("completed","partial") or f.status != "neutral_observation"
                or f.reliability < .4 or f.measurement_coverage < ev.policy.min_coverage
                or {"variable_signal","time_gap"}.intersection(f.warnings)):
            withheld[f.rule_id] = [f.status, *f.warnings]
        else:
            cards.append(describe(f, ev.policy.angle_tolerance))
    cards.sort(key=lambda c: (-c.reliability, c.id))
    primary, suggestions = [], []
    for card in cards:
        if any(card.category == other.category for other in primary):
            continue
        primary.append(card)
        suggestions.append(next(a for a in LIBRARY if card.id in a.rules))
        if len(primary) == 3:
            break
    if not cards:
        tips.append("Record one clear forehand with your full body visible and the camera steady.")
    if "preparation" not in ev.phase_summaries:
        tips.append("Preparation was unclear. Start recording a few seconds before you swing.")
    if "recovery" not in ev.phase_summaries:
        tips.append("Recovery was unclear. Keep recording until you return to your ready position.")
    if any(k.startswith("LB") and "required_phase_missing" not in v for k,v in withheld.items()):
        tips.append("Keep both knees and feet visible throughout the recording.")
    return Feedback(primary_observations=primary, practice_suggestions=suggestions,
                    recording_improvements=tips[:3], observations=cards, withheld=withheld)
