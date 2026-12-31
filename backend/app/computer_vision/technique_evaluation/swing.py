from math import isfinite

import numpy as np

from .features import edge_masks, statistics
from .reliability import Unavailable, assess
from .rules import BACK, CONTACT, FOLLOW, FORWARD


def robust_slope(t, speed):
    """Median of longer elapsed-time secants, avoiding noisy adjacent differences."""
    if len(t) < 7 or np.ptp(t) < 150 or np.max(np.diff(t)) > 60 or np.min(np.diff(t)) <= 0:
        raise Unavailable("insufficient_temporal_resolution")
    # Reject alternating jitter even when the median long secant is flat.
    travel = np.abs(np.diff(speed)).sum()
    if travel > 3 * max(np.ptp(speed), 1e-6):
        raise Unavailable("oscillating_speed")
    # Bound work for very high frame rates.
    rows = np.unique(np.linspace(0, len(t)-1, min(60, len(t))).round().astype(int))
    a, b = np.triu_indices(len(rows), 1)
    dt = t[rows[b]] - t[rows[a]]
    slopes = (speed[rows[b]] - speed[rows[a]]) * 1000 / dt
    slopes = slopes[dt >= 0.4 * np.ptp(t)]
    low, middle, high = np.percentile(slopes, [25, 50, 75])
    if low < 0 < high or high - low > max(2 * abs(middle), 1):
        raise Unavailable("inconsistent_speed_trend")
    return middle


def evaluate(ctx):
    times = ctx.times
    xy = np.column_stack([ctx.values["wrist_x"], ctx.values["wrist_y"]])
    speeds = ctx.values["relative_speed"]
    peak = ctx.phase.keyframes.peak_wrist_speed
    event = ctx.phase.keyframes.estimated_contact
    contact = ctx.phase.contact_window
    abrupt = any(w.code == "abrupt_speed_peak" for w in ctx.phase.warnings)

    def movement(groups, flags):
        phase = FOLLOW if FOLLOW in groups else next(iter(groups))
        g = groups[phase]
        t, points = times[g], xy[g]
        a, b = edge_masks(t)
        path = np.linalg.norm(np.diff(points, axis=0), axis=1).sum()
        delta = np.median(points[b], axis=0) - np.median(points[a], axis=0)
        details = {"dx": delta[0], "dy": delta[1], "path_length": path, "duration_ms": t[-1]-t[0],
                   "progression_ratio": np.linalg.norm(points[-1]-points[0]) / path if path else 0}
        if phase == FOLLOW:
            if not ctx.phase.keyframes.follow_through_end:
                flags.add("truncated_follow_through")
            text = "Projected continuation after the window. The arm may keep wrapping."
        elif phase == FORWARD:
            text = "Forward wrist displacement relative to the torso."
        else:
            text = "Wrist displacement relative to the torso during take-back."
        return np.linalg.norm(delta), details, text

    def speed_change(groups, flags):
        phase, g = next(iter(groups.items()))
        stats = statistics(ctx, g, "relative_speed")
        details = {"start": stats.start, "end": stats.end}
        if abrupt:
            flags.add("abrupt_speed_peak")
        if phase == FOLLOW and not ctx.phase.keyframes.follow_through_end:
            flags.add("truncated_follow_through")
        if phase == FORWARD:
            top = g[np.argmax(speeds[g])]
            prominence = speeds[top] - stats.median
            if "variable_signal" in flags and speeds[top] > 2 * stats.p90:
                flags.add("isolated_speed_spike")
            elif prominence > 0.2 * max(stats.median, ctx.phase.rules.min_speed):
                details.update(peak_frame=ctx.indices[top], peak_ms=times[top], peak=speeds[top],
                               peak_above_median=prominence)
            else:
                flags.add("weak_speed_peak")
        trend = "decreased" if stats.change < 0 else "increased" if stats.change > 0 else "was unchanged"
        return stats.change, details, f"Projected speed {trend} across the sampled interval."

    def acceleration(groups, flags):
        ids = groups[FORWARD]
        if abrupt or "variable_signal" in flags or ctx.bridged[ids].any():
            raise Unavailable("noisy_speed_signal")
        slope = robust_slope(times[ids], speeds[ids])
        return slope, {}, "Time-based trend of projected speed over the forward swing."

    def timing(groups, flags):
        i = ctx.index(peak)
        raw = ctx.values["playing_wrist_speed_px_s"][i]
        if not isfinite(raw) or not any(i in ids for ids in groups.values()):
            raise Unavailable("peak_speed_missing")
        if abrupt:
            flags.add("abrupt_speed_peak")
        flags.add("shared_wrist_signal")
        location = ("before" if peak.timestamp_ms < contact.start.timestamp_ms else
                    "after" if peak.timestamp_ms > contact.end.timestamp_ms else "within")
        return peak.timestamp_ms-event.timestamp_ms, {
            "peak_frame": peak.frame_index, "peak_ms": peak.timestamp_ms, "peak_px_s": raw,
            "event_ms": event.timestamp_ms, "window_start_ms": contact.start.timestamp_ms,
            "window_end_ms": contact.end.timestamp_ms,
        }, f"Peak speed fell {location} the proxy window. Both use wrist motion."

    def continuity(groups, flags):
        g = groups[FORWARD]
        if ctx.bridged[g].any():
            raise Unavailable("tracking_gap")
        if len(g) < 6 or "variable_signal" in flags:
            raise Unavailable("insufficient_continuity_evidence")
        threshold = 0.2 * np.percentile(speeds[g], 90)
        moving = speeds[g] > threshold
        longest = slow_frames = 0
        start = None
        for i, active in enumerate(moving):
            if not active and start is None:
                start = i
            if active and start is not None:
                if start >= 2 and i + 1 < len(g) and moving[start-2:start].all() and moving[i+1]:
                    duration = times[g[i-1]] - times[g[start]]
                    if duration > longest:
                        longest, slow_frames = duration, i - start
                start = None
        if longest >= ctx.phase.rules.stable_ms:
            text = "A sustained interior low-speed interval was observed. Its cause is unknown."
        else:
            text = "No sustained interior low-speed interval was resolved."
        return longest, {"threshold_torso_s": threshold, "slow_frames": slow_frames,
                         "stable_ms": ctx.phase.rules.stable_ms}, text

    def continuation(phase, ids):
        if phase == FOLLOW:
            return ids[times[ids] >= contact.end.timestamp_ms]
        return ids

    def after_peak(phase, ids):
        return ids[times[ids] >= peak.timestamp_ms] if peak else ids

    coords = ["wrist_x", "wrist_y"]
    speed = ["relative_speed"]
    return [
        assess(ctx, "SW01", coords, movement, continuous=True),
        assess(ctx, "SW02", coords, movement, continuous=True),
        assess(ctx, "SW03", speed, speed_change, continuous=True),
        assess(ctx, "SW04", speed, acceleration, continuous=True),
        assess(ctx, "SW05", ["playing_wrist_speed_px_s"], timing,
               keys=("peak_wrist_speed", "estimated_contact")),
        assess(ctx, "SW06", coords, movement, keys=("estimated_contact",),
               subset=continuation, continuous=True, context_only=(CONTACT,)),
        assess(ctx, "SW07", speed, speed_change, keys=("peak_wrist_speed",),
               subset=after_peak, continuous=True),
        assess(ctx, "SW08", speed, continuity, continuous=True),
    ]
