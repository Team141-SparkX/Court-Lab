import numpy as np

from .features import statistics
from .reliability import Unavailable, assess, direction
from .rules import BACK, CONTACT


def evaluate(ctx):
    elbow = "playing_elbow_angle"

    def angle(groups, flags):
        phase, ids = next(iter(groups.items()))
        stats = statistics(ctx, ids, elbow)
        details = {"range": stats.range, "p10": stats.p10, "p90": stats.p90}
        if phase == BACK:
            key = ctx.phase.keyframes.maximum_backswing
            if (key and key.reliability >= ctx.policy.min_phase_reliability
                    and ctx.index(key) in ids):
                details["at_reversal"] = ctx.values[elbow][ctx.index(key)]
                details["reversal_frame"] = key.frame_index
                details["reversal_reliability"] = key.reliability
            else:
                flags.add("reversal_unavailable")
            return stats.median, details, "Median playing elbow angle during take-back."
        if phase == CONTACT:
            return stats.median, details, "Median elbow angle across the estimated contact window."
        details.update(start=stats.start, end=stats.end)
        trend = direction(stats.change, ctx.policy.angle_tolerance, "extended", "flexed")
        return stats.change, details, f"The projected playing elbow {trend} during the forward swing."

    def orientation(field):
        def describe(groups, flags):
            details = {}
            for name, ids in groups.items():
                stats = statistics(ctx, ids, field)
                details[name + "_change"] = stats.change
                details[name + "_median"] = stats.median
            values = ctx.values[field][np.unique(np.concatenate(list(groups.values())))]
            if np.ptp(values) > (180 if field == "torso_inclination" else 90):
                raise Unavailable("orientation_wrap")
            return np.median(values), details, "Median projected " + field.replace("_", " ") + "."
        return describe

    return [
        assess(ctx, "UB01", [elbow], angle),
        assess(ctx, "UB02", [elbow], angle),
        assess(ctx, "UB03", [elbow], angle, keys=("estimated_contact",)),
        assess(ctx, "UB04", ["torso_inclination"], orientation("torso_inclination")),
        assess(ctx, "UB05", ["shoulder_tilt"], orientation("shoulder_tilt")),
        assess(ctx, "UB06", ["hip_tilt"], orientation("hip_tilt")),
    ]
