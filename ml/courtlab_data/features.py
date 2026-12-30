"""Fixed-order inputs. No filename, class, partition, hand or player metadata."""
import numpy as np

ANGLES = ("left_elbow_angle", "right_elbow_angle", "left_knee_flexion",
          "right_knee_flexion", "torso_inclination")
JOINTS = {"left_wrist": 15, "right_wrist": 16, "left_shoulder": 11,
          "right_shoulder": 12, "left_hip": 23, "right_hip": 24}
SCHEMA = (["duration_s", "coverage"]
          + [joint+"_"+suffix for joint in JOINTS for suffix in ("x_range", "y_range", "height")]
          + [side+"_"+suffix for side in ("left", "right")
             for suffix in ("displacement", "speed_median", "speed_p90", "peak_fraction")]
          + ["wrist_speed_difference"]
          + [key+"_"+suffix for key in ANGLES for suffix in ("p10", "median", "p90")])


def percentile(values, q):
    finite = values[np.isfinite(values)]
    return float(np.percentile(finite, q)) if len(finite) else np.nan


def features(seq, record, gap_ms):
    t, xy = seq["times"], seq["xy"]
    dt = np.diff(t)
    if len(t) < 2 or (dt <= 0).any() or not np.isfinite(t).all():
        raise ValueError("Invalid timestamps")
    result = [(t[-1]-t[0])/1000, seq["mask"].mean()]
    for j in JOINTS.values():
        for axis in range(2):
            v = xy[:, j, axis]
            result.append(percentile(v, 90)-percentile(v, 10))
        result.append(-percentile(xy[:, j, 1], 50))
    medians = []
    for j in (15, 16):
        points = xy[:, j]
        speeds = np.linalg.norm(np.diff(points, axis=0), axis=1) * 1000 / dt
        speeds[dt > gap_ms] = np.nan
        speeds[~np.isfinite(speeds)] = np.nan
        peak = np.nan
        if np.isfinite(speeds).any():
            peak = (t[np.nanargmax(speeds)+1]-t[0])/(t[-1]-t[0])
        medians.append(percentile(speeds, 50))
        result.extend([np.linalg.norm(points[-1]-points[0]), medians[-1], percentile(speeds, 90), peak])
    result.append(medians[0]-medians[1])
    for name in ANGLES:
        values = np.array([f.measurements.get(name) for f in record.frames], dtype=float)
        result.extend(percentile(values, q) for q in (10, 50, 90))
    values = np.asarray(result, dtype=float)
    values[~np.isfinite(values)] = np.nan
    if len(values) != len(SCHEMA):
        raise ValueError("Feature schema mismatch")
    return values
