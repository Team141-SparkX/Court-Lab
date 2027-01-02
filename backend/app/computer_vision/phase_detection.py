"""Single intended forehand. Intervals share transition instants, not durations."""
import numpy as np

from app.computer_vision.phase_signals import prepare
from app.computer_vision.swing_candidates import find_swings
from app.schemas.phase import (
    Boundary, CandidateEvidence, Interval, KeyFrame, KeyFrames, Outcome, PhaseWarning,
)


def reliability(signal, swing, rules, competition, coverage):
    """Heuristic evidence strength, never a probability or a technique grade."""
    region = slice(swing.left, swing.right + 1)
    amplitude = min(1, swing.amplitude / (2 * rules.min_amplitude))
    continuity = float(signal.observed[region].mean())
    quality = float(signal.confidence[region].mean())
    support = min(1, len(swing.support) / 3)
    score = (coverage + continuity + quality + amplitude + swing.prominence
             + swing.consistency + support) / 7
    return float(score * (1 - 0.35 * competition))


def nearest_observation(signal, start, end, target):
    indices = np.flatnonzero(signal.observed[start:end+1]) + start
    return int(indices[np.argmin(np.abs(signal.times[indices] - target))])


def contact_region(signal, swing):
    """Time centroid of the contiguous high-speed core, with one sample of uncertainty."""
    speed, times = signal.speed, signal.times
    a = b = swing.peak
    cutoff = 0.6 * speed[a]
    while a > swing.left and speed[a - 1] >= cutoff:
        a -= 1
    while b < swing.right and speed[b + 1] >= cutoff:
        b += 1
    core = np.arange(a, b + 1)
    weights = speed[core] * (times[np.minimum(core + 1, swing.end)]
                             - times[np.maximum(core - 1, swing.start)])
    center = np.average(times[core], weights=weights)
    event = nearest_observation(signal, a, b, center)
    return event, max(swing.start, a - 1), min(swing.end, b + 1)


def turning_point(signal, projection, origin, stop, direction, tolerance):
    """Walk out from a burst until a material reversal."""
    best = origin
    for i in range(origin + direction, stop + direction, direction):
        if not signal.observed[i]:
            continue
        gain = direction * (projection[i] - projection[best])
        if gain > 0:
            best = i
        elif gain < -tolerance:
            break
    return best


def stable_regions(signal, start, end, rules):
    slow = (signal.speed <= 0.45 * rules.min_speed) & signal.observed
    first = None
    for i in range(start, end + 1):
        if slow[i] and first is None:
            first = i
        if first is not None and (not slow[i] or i == end):
            last = i if slow[i] else i - 1
            if signal.times[last] - signal.times[first] >= rules.stable_ms:
                yield first, last
            first = None


def detect_phases(source, record, hand, rules):
    signal = prepare(source, record, hand, rules)
    frames = record.frames
    times, speed = signal.times, signal.speed
    coverage = float(signal.observed.mean())
    warnings = []
    keys = KeyFrames()
    phases = []
    evidence = []
    threshold = None

    def warn(code, explanation):
        warnings.append(PhaseWarning(code=code, explanation=explanation))

    def boundary(i):
        return Boundary(frame_index=frames[i].frame_index, timestamp_ms=frames[i].timestamp_ms)

    def interval(name, a, b, score, reason):
        return Interval(name=name, start=boundary(a), end=boundary(b),
                        duration_ms=int(times[b] - times[a]), reliability=score, reason=reason)

    def finish(status, score=0.0, window=None):
        if not phases:
            phases.append(interval("unclassified", 0, len(frames) - 1, 0, "No selected swing"))
        return Outcome(
            status=status, reliability=score, signal_coverage_percent=100 * coverage,
            measurement_coverage_percent=record.summary.coverage_percent,
            interpolated_frames=signal.interpolated, torso_length_px=signal.torso_length,
            speed_threshold_torso_s=threshold, candidates=evidence, phases=phases,
            keyframes=keys, contact_window=window, warnings=warnings,
        )

    if signal.spikes:
        warn("tracking_spike", "Isolated out-and-back wrist excursions were discarded.")
    if signal.interpolated:
        warn("short_gap", "Short missing spans were bridged for motion estimation only.")
    if np.any(signal.confidence == 0) or len(signal.runs) > 1:
        warn("signal_gap", "Motion evidence stops at unbridged gaps.")
    usable = any(signal.observed[a:b+1].sum() >= 5 and times[b] - times[a] >= 2 * rules.min_sustain_ms
                 for a, b in signal.runs)
    if not usable:
        warn("insufficient_signal", "Too few continuous reliable wrist and torso samples.")
        return finish("insufficient_data")

    swings, threshold = find_swings(signal, rules)
    for c in swings:
        evidence.append(CandidateEvidence(
            peak=boundary(c.peak), peak_speed_torso_s=speed[c.peak],
            amplitude_torso=c.amplitude, sustained_ms=int(times[c.right] - times[c.left]),
            direction_consistency=c.consistency, prominence=c.prominence,
            supporting_signals=c.support, rank=c.rank,
        ))
    if not swings:
        warn("no_burst", "No sustained, prominent and sufficiently large wrist sweep.")
        return finish("no_swing_detected")
    swing = swings[0]
    competition = swings[1].rank / swing.rank if len(swings) > 1 else 0
    if competition >= rules.competition_ratio:
        warn("competing_swings", "Multiple similarly strong bursts prevent a unique selection.")
        return finish("ambiguous")
    if competition:
        warn("secondary_burst", "A weaker movement burst reduced the reliability of selection.")
    coverage_factor = (coverage + record.summary.coverage_percent / 100) / 2
    strength = reliability(signal, swing, rules, competition, coverage_factor)
    event, low, high = contact_region(signal, swing)
    projection = signal.positions @ swing.axis
    tolerance = 0.25 * rules.min_amplitude
    pivot = turning_point(signal, projection, swing.peak, swing.start, -1, tolerance)
    end = turning_point(signal, projection, swing.peak, swing.end, 1, tolerance)
    if not pivot < event < end:
        warn("unclear_transition", "Reliable observations do not bracket the main burst.")
        return finish("insufficient_data")

    if any("narrow_torso_projection" in f.quality.warnings or "crossed_torso" in f.quality.warnings
           for f in frames[pivot:end+1]):
        warn("torso_projection", "Foreshortening or crossing reduces body-reference reliability.")

    def quality(a, b):
        return float(strength * np.mean(signal.confidence[a:b+1]))

    def key(i, reason, weight=1.0):
        return KeyFrame(
            **boundary(i).model_dump(), reason=reason,
            reliability=strength * signal.confidence[i] * weight,
            measurements={**signal.support[i], "relative_speed_torso_s": speed[i],
                          "axis_position_torso": projection[i]},
        )

    def add(name, a, b, reason):
        phases.append(interval(name, a, b, quality(a, b), reason))

    # The previous maximum along the locally learned axis bounds the take-back.
    pre = np.flatnonzero(signal.observed[swing.start:pivot+1]) + swing.start
    back = pivot
    for i in reversed(pre):
        if projection[i] > projection[back]:
            back = int(i)
        elif projection[back] - projection[i] > tolerance:
            break
    has_back = (projection[back] - projection[pivot] >= rules.min_amplitude * 0.4
                and times[pivot] - times[back] >= rules.min_sustain_ms)
    if not has_back and not swing.clipped_onset and (swing.start > 0 or swing.end < len(frames) - 1):
        warn("interrupted_burst", "A tracking break leaves no supported reversal for this burst.")
        return finish("insufficient_data")
    first = pivot
    if has_back:
        # Trim a stationary plateau at the start of the take-back.
        initial = projection[back]
        for i in pre[pre >= back]:
            if initial - projection[i] > tolerance / 2 or speed[i] > 0.45 * rules.min_speed:
                break
            back = int(i)
        rests = list(stable_regions(signal, swing.start, back, rules))
        first = back
        if rests and times[back] - times[rests[-1][1]] <= rules.max_gap_ms:
            first, stable_end = rests[-1]
            keys.preparation_reference = key(stable_end, "Stable wrist before take-back")
            add("preparation", first, back, "Low relative speed before take-back")
        else:
            warn("preparation_unseen", "No stable preparation immediately before the take-back.")
        if back == swing.start and speed[back] > 0.45 * rules.min_speed:
            warn("backswing_truncated", "The visible take-back begins in motion. Its onset is unknown.")
        else:
            keys.backswing_start = key(back, "Observed onset of movement against the swing axis")
        keys.maximum_backswing = key(pivot, "Projected wrist reversal before the main burst")
        add("backswing", back, pivot, "Wrist moved opposite to the subsequent sweep")
    else:
        warn("backswing_unseen", "No reliable take-back reversal before acceleration.")
        # Start only at the supported onset, not at an earlier stationary plateau.
        active = [i for i in pre if speed[i] >= 0.5 * rules.min_speed and i < event]
        if active:
            first = pivot = int(active[0])
    if first > 0:
        phases.insert(0, interval("unclassified", 0, first - 1, 0, "Unsupported leading samples"))
    if swing.clipped_onset:
        warn("forward_swing_truncated", "Tracking resumed mid-sweep. The onset is unknown.")
    else:
        keys.forward_swing_start = key(pivot, "Onset of the sustained sweep toward the burst")
    add("forward_swing", pivot, event, "Directed acceleration toward the high-speed core")

    raw = f"{hand}_wrist_speed_px_s"
    eligible = [i for i in range(pivot + 1, end + 1)
                if signal.observed[i] and signal.observed[i - 1] and signal.support[i][raw] is not None]
    abrupt = False
    if eligible:
        peak = max(eligible, key=lambda i: signal.support[i][raw])
        neighbours = [signal.support[i][raw] for i in eligible
                      if i != peak and abs(times[i] - times[peak]) <= rules.max_gap_ms]
        abrupt = len(neighbours) >= 2 and signal.support[peak][raw] > 2 * np.median(neighbours)
        if abrupt:
            warn("abrupt_speed_peak", "The saved speed peak may include tracking jitter.")
        keys.peak_wrist_speed = key(
            peak, "Highest saved image-plane wrist speed in the main sweep", 0.75 if abrupt else 1
        )
    else:
        warn("peak_unavailable", "No valid measured speed pair in the selected sweep.")
    keys.estimated_contact = key(
        event, "Time centroid of the relative speed core", 0.6 if abrupt else 0.75
    )
    window = interval("estimated_contact", low, high, keys.estimated_contact.reliability,
                      "High-speed core plus one sample on each side; impact is unobserved")

    last = event
    if (projection[end] - projection[event] >= tolerance
            and speed[end] < 0.8 * speed[swing.peak]
            and times[end] - times[event] >= rules.min_sustain_ms):
        add("follow_through", event, end, "Post-event continuation and slowing or reversal")
        if end == swing.end and speed[end] > 0.45 * rules.min_speed:
            warn("follow_through_truncated", "The forward excursion still moves at the signal boundary.")
        else:
            keys.follow_through_end = key(end, "End of projected excursion; arm wrap may continue")
        last = end
        for a, b in stable_regions(signal, end, swing.end, rules):
            if projection[end] - projection[b] >= tolerance:
                add("recovery", end, b, "Return from excursion to a low-speed interval")
                keys.recovery_reference = key(b, "Stable sample after returning movement")
                last = b
                break
        if last == end:
            warn("recovery_unseen", "No sustained stable return before the signal ended.")
    else:
        warn("follow_through_unseen", "Continuation and deceleration lack sufficient support.")
    if last < len(frames) - 1:
        phases.append(interval("unclassified", last + 1, len(frames) - 1, 0,
                               "No further supported phase"))
    supported = sum(p.name != "unclassified" for p in phases)
    overall = strength * (0.65 + 0.35 * supported / 5) * (0.9 if abrupt else 1)
    return finish("detected" if supported == 5 else "partial", overall, window)
