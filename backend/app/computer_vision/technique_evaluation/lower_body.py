import numpy as np

from .features import edge_masks, statistics
from .reliability import assess, direction
from .rules import PRE


def evaluate(ctx):
    v = ctx.values
    knees = ["bilateral_flexion"]

    def preparation(groups, flags):
        g = groups[PRE]
        details = {}
        for side in ("left", "right"):
            stats = statistics(ctx, g, side + "_knee_flexion")
            details[side + "_median"] = stats.median
            details[side + "_range"] = stats.range
        return np.median(v["bilateral_flexion"][g]), details, "Paired knee flexion during preparation."

    def compare(groups, flags):
        first, last = groups.values()
        data = v["bilateral_flexion"]
        a, b = np.median(data[first]), np.median(data[last])
        trend = direction(b-a, ctx.policy.angle_tolerance, "increased", "decreased")
        return b-a, {"initial_median": a, "later_median": b}, f"Median paired knee flexion {trend}."

    def width(groups, flags):
        details = {}
        for phase, g in groups.items():
            stats = statistics(ctx, g, "stance_width_normalised")
            details[phase + "_median"] = stats.median
            details[phase + "_change"] = stats.change
        return (np.median(v["stance_width_normalised"][np.unique(np.concatenate(list(groups.values())))]),
                details, "Projected ankle spacing relative to visible torso length.")

    def feet(groups, flags):
        details = {}
        for phase, g in groups.items():
            a, b = edge_masks(ctx.times[g])
            for side in ("left", "right"):
                p = np.column_stack([v[f"{side}_ankle_{axis}"][g] for axis in "xy"])
                details[phase + "_" + side] = np.linalg.norm(np.median(p[b], 0) - np.median(p[a], 0))
        largest = max(details.values())
        for phase, g in groups.items():
            details[phase + "_width_change"] = statistics(ctx, g, "stance_width_normalised").change
        return largest, details, "Largest hip-relative ankle shift. Intentional footwork is possible."

    def difference(groups, flags):
        ids = np.unique(np.concatenate(list(groups.values())))
        diff = v["knee_difference"][ids]
        return np.median(diff), {"median_absolute": np.median(abs(diff))}, (
            "Left minus right knee flexion. Unequal loading may be intentional."
        )

    return [
        assess(ctx, "LB01", knees, preparation),
        assess(ctx, "LB02", knees, compare),
        assess(ctx, "LB03", knees, compare),
        assess(ctx, "LB04", ["stance_width_normalised"], width),
        assess(ctx, "LB05", ["stance_width_normalised", "left_ankle_x", "left_ankle_y",
                             "right_ankle_x", "right_ankle_y"], feet),
        assess(ctx, "LB06", ["knee_difference"], difference),
    ]
