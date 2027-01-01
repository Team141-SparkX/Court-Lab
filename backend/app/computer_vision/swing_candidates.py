"""Rank sustained, directed motion bursts. All offsets index stored samples."""
from dataclasses import dataclass

import numpy as np

from app.computer_vision.phase_signals import Signal
from app.schemas.phase import PhaseRules


@dataclass
class Swing:
    start: int
    end: int
    peak: int
    left: int
    right: int
    axis: np.ndarray
    amplitude: float
    consistency: float
    prominence: float
    support: list[str]
    rank: float


def supporting_changes(samples, scale):
    changes = []
    for name in samples[0]:
        if name.endswith("elbow_angle"):
            minimum = 15
        elif name.endswith("knee_flexion") or name == "torso_inclination":
            minimum = 6
        elif name == "stance_width_normalised":
            minimum = 0.12
        elif name == "wrist_to_playing_shoulder_px":
            minimum = 0.2 * scale
        else:
            continue
        values = [s[name] for s in samples if s.get(name) is not None]
        if len(values) >= 2 and max(values) - min(values) >= minimum:
            changes.append(name)
    return changes


def find_swings(signal: Signal, rules: PhaseRules):
    times, p, speed = signal.times, signal.positions, signal.speed
    baseline = float(np.percentile(speed[signal.observed], 20))
    threshold = max(rules.min_speed, 1.8 * baseline)
    candidates = []
    for start, end in signal.runs:
        if signal.observed[start:end+1].sum() < 5:
            continue
        for i in range(start + 1, end):
            peak = speed[i]
            if (peak < threshold
                    or peak < speed[i - 1] or peak <= speed[i + 1]):
                continue
            # A temporally local chord defines the swing axis in either camera direction.
            a = max(start, int(times.searchsorted(times[i] - 200)))
            b = min(end, int(times.searchsorted(times[i] + 200, side="right")) - 1)
            vector = p[b] - p[a]
            amplitude = float(np.linalg.norm(vector))
            if amplitude < rules.min_amplitude or min(i - a, b - i) < 1:
                continue
            axis = vector / amplitude
            before = (p[i] - p[a]) @ axis
            after = (p[b] - p[i]) @ axis
            if min(before, after) < rules.min_amplitude * 0.15:
                continue
            distance = np.linalg.norm(np.diff(p[a:b+1], axis=0), axis=1).sum()
            consistency = float(amplitude / distance)
            if consistency < 0.65:
                continue
            left = right = i
            floor = max(0.5 * threshold, 0.35 * peak)
            while left > a and speed[left - 1] >= floor:
                left -= 1
            while right < b and speed[right + 1] >= floor:
                right += 1
            # Require elapsed support, independent of the source frame rate.
            duration = times[right] - times[left]
            if duration < rules.min_sustain_ms or signal.observed[left:right+1].sum() < 2:
                continue
            flank = max(speed[a:i].min(), speed[i+1:b+1].min())
            prominence = float(max(0, 1 - flank / peak))
            if prominence < 0.18:
                continue
            changes = supporting_changes(signal.support[a:b+1], signal.torso_length)
            rank = float(np.sqrt(amplitude * peak) * consistency * (0.6 + 0.4 * prominence)
                         * (1 + 0.04 * min(4, len(changes))))
            # A short bridge can contain the local maximum. Anchor evidence to a real sample.
            measured = np.flatnonzero(signal.observed[left:right+1]) + left
            measured = measured[(measured > a) & (measured < b)]
            if not len(measured):
                continue
            anchor = int(measured[np.argmax(speed[measured])])
            candidates.append(Swing(start, end, anchor, left, right, axis, amplitude,
                                    consistency, prominence, changes, rank))
    # Suppress neighbouring maxima of the same burst, not separate strokes.
    distinct = []
    for candidate in sorted(candidates, key=lambda c: -c.rank):
        if all(abs(times[candidate.peak] - times[c.peak]) >= 400 for c in distinct):
            distinct.append(candidate)
    return distinct, threshold
