"""Describe saved evidence only. No classifier or comparison score enters this module."""
from math import isfinite
from app.computer_vision.technique_evaluation.rules import BY_ID
from app.schemas.analysis import CoachingCue, Feedback, Observation, Practice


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
    activity("rhythm","One smooth swing","Connect the forward swing to your finish.",
             ["Without a ball, take your hand back slowly.",
              "Say 'through' as you swing forward and let your arm finish naturally.",
              "Repeat five times at a comfortable pace. Check one replay for a stop and restart."],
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


# Only these observations have a beginner cue. Other findings stay in details.
CUES = {
    "SW01": ("Watch your take-back", "We tracked your hitting hand as you prepared to swing.",
             "Seeing when you take your hand back can help you plan the move forward.",
             "Compare where your hand turns around on two slow swings."),
    "SW02": ("Trace your forward swing", "We tracked your hitting hand during the forward swing.",
             "Following your hand helps you see how the take-back connects to the swing.",
             "Watch your hand change direction, then copy the movement slowly without a ball."),
    "SW06": ("Watch your finish", "We tracked your hand after the likely hitting moment.",
             "Watching the finish can help you link it to the rest of your swing.",
             "Let your hand finish comfortably and compare two replays."),
    "UB02": ("Watch your hitting arm", "We could see your elbow during the forward swing.",
             "Different players use different arm shapes. You can compare your own swings.",
             "Try a few slow swings with a relaxed arm, without forcing it straight."),
    "LB01": ("Check your starting position", "We could see both knees as you got ready.",
             "A relaxed starting position can help you move towards the ball.",
             "Try starting with a comfortable bend in your knees before you swing."),
}


def coaching(card, finding, ev):
    if "forward_swing_truncated" in ev.warnings and "forward_swing" in card.phases:
        return None
    if (card.reliability < .7 or finding.valid_frame_count < 6
            or finding.interpolation_fraction or finding.measurement_coverage < 1
            or set(card.warnings) - {"partial_timeline", "contact_proxy"}
            or any(p not in ev.phase_summaries for p in card.phases)):
        return None
    kind = "observation"
    limitation = "This camera view cannot show the full movement in depth."
    if card.id == "SW08":
        speed = ev.phase_summaries["forward_swing"].statistics.get("relative_speed")
        threshold = finding.details.get("threshold_torso_s", 0)
        if not speed or threshold <= 0 or speed.median <= threshold:
            return None
        if card.value == 0 and speed.minimum > threshold:
            kind = "strength"
            title = "Continuous forward swing"
            noticed = "Your hitting hand kept moving in this view with no long pause detected."
            action = "Keep that flowing movement when you swing without a ball."
        elif (finding.details.get("slow_frames", 0) >= 3
              and card.value >= finding.details.get("stable_ms", float("inf"))
              and "abrupt_speed_peak" not in ev.warnings):
            kind = "improvement"
            title = "Try a smoother forward swing"
            noticed = "Your hand seemed to slow down in the middle of the swing, then pick up again."
            action = "Replay the swing. If you see a stop, try swinging through in one relaxed motion."
        else:
            return None
        why = "A steady rhythm can help you connect the swing to your finish."
        limitation = "Moving towards the camera can look like slowing down. Short pauses can be missed."
    elif card.id in CUES:
        title, noticed, why, action = CUES[card.id]
        if card.id == "UB02" and abs(card.value) > ev.policy.angle_tolerance:
            change = "bent" if card.value < 0 else "straightened"
            noticed = f"Your hitting arm {change} as you swung forward."
        if card.id == "SW06":
            limitation = "The hitting moment is estimated from your hand. We cannot see exact ball contact."
    else:
        return None
    drill = next(a for a in LIBRARY if card.id in a.rules)
    return CoachingCue(classification=kind, title=title, noticed=noticed, why=why,
                       action=action, limitation=limitation, drill_id=drill.id, priority=1)


def build(ev):
    cards, withheld, tips = [], {}, []
    for f in ev.results:
        if (ev.status not in ("completed","partial") or f.status != "neutral_observation"
                or f.observed_value is None or not isfinite(f.observed_value) or not f.supporting_frames
                or f.reliability < .4 or f.measurement_coverage < ev.policy.min_coverage
                or {"variable_signal","time_gap"}.intersection(f.warnings)):
            withheld[f.rule_id] = [f.status, *f.warnings]
        else:
            card = describe(f, ev.policy.angle_tolerance)
            card.cue = coaching(card, f, ev)
            cards.append(card)
    cards.sort(key=lambda c: (-c.reliability, c.id))
    primary, suggestions = [], []
    candidates = [c for c in cards if c.cue]
    candidates.sort(key=lambda c: (c.cue.classification == "observation", -c.reliability,
                                   c.id != "SW02", c.id))
    for card in candidates:
        if any(card.category == other.category for other in primary):
            continue
        card.cue.priority = len(primary) + 1
        primary.append(card)
        suggestions.append(next(a for a in LIBRARY if a.id == card.cue.drill_id))
        if len(primary) == 3:
            break
    for card in cards:
        if card not in primary:
            card.cue = None
    if "forward_swing_truncated" in ev.warnings:
        tips.append("Wrist tracking resumed mid-swing. Check Detailed coaching feedback for available measurements. Keep the wrist visible through the take-back.")
    elif "competing_swings" in ev.warnings:
        tips.append("Several movements looked equally strong. Trim the clip to one forehand with a brief pause before and after.")
    elif "no_burst" in ev.warnings:
        tips.append("No clear wrist sweep was visible. Check the selected hitting hand and film the whole swing from the side.")
    elif "insufficient_signal" in ev.warnings or "interrupted_burst" in ev.warnings:
        tips.append("Tracking lost the hitting wrist or torso. Keep both visible throughout the swing.")
    elif not primary and cards:
        tips.append("Some measurements are visible in Detailed coaching feedback, but the evidence is too limited to recommend a drill.")
    elif not primary:
        tips.append("Use a steady camera and keep your hitting hand and full body in view for one forehand.")
    if "preparation" not in ev.phase_summaries:
        tips.append("Preparation was unclear. Start recording a few seconds before you swing.")
    if "recovery" not in ev.phase_summaries:
        tips.append("Recovery was unclear. Keep recording until you return to your ready position.")
    if any(k.startswith("LB") and "required_phase_missing" not in v for k,v in withheld.items()):
        tips.append("Keep both knees and feet visible throughout the recording.")
    return Feedback(primary_observations=primary, practice_suggestions=suggestions,
                    recording_improvements=tips[:3], observations=cards, withheld=withheld)
