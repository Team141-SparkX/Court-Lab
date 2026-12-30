"""Experimental movement asymmetry, never a source of confirmed metadata."""
import numpy as np

from .dataset import CONFIG


def estimate(seq, review, checksum):
    xy = seq["xy"]
    dt = np.diff(seq["times"])/1000
    visible = seq["mask"][:, 13:17].all(axis=1)
    paired = visible[:-1] & visible[1:] & (dt > 0) & (dt <= CONFIG["max_gap_ms"]/1000)
    evidence = dict(paired_fraction=float(paired.mean()), intervals=int(paired.sum()))
    reasons = []
    guess, reliability = "unknown", 0.
    if paired.sum() < 5 or paired.mean() < .4:
        reasons.append("insufficient_continuous_bilateral_tracking")
    else:
        for i, side in enumerate(("left", "right")):
            wrist = xy[:, 15+i]
            speed = np.linalg.norm(np.diff(wrist, axis=0)[paired], axis=1)/dt[paired]
            elbow = np.linalg.norm(np.diff(xy[:, 13+i], axis=0)[paired], axis=1)/dt[paired]
            amplitude = np.linalg.norm(np.diff(np.percentile(wrist[1:][paired], [10, 90], axis=0), axis=0))
            active = np.zeros(len(dt), bool)
            active[paired] = speed > .5
            sustained = (active[1:] & active[:-1]).sum()/paired.sum()
            evidence[side] = dict(amplitude=float(amplitude), speed=float(np.median(speed)),
                                  elbow_speed=float(np.median(elbow)), sustained=float(sustained))
        a, b = evidence["left"], evidence["right"]
        contrast = np.mean([(a[k]-b[k])/(a[k]+b[k]+1e-6) for k in a])
        evidence["contrast"] = float(contrast)
        side = "left" if contrast > 0 else "right"
        if evidence[side]["amplitude"] < .25 or evidence[side]["sustained"] < .1:
            reasons.append("weak_motion")
        if abs(contrast) < .18:
            reasons.append("ambiguous_asymmetry")
        if not reasons:
            guess, reliability = side, float(abs(contrast)*paired.mean())
    reviewed = bool(checksum and review.get("checksum") == checksum and review.get("confirmed") is True
                    and review.get("evidence"))
    hand = review.get("handedness") if reviewed else None
    confirmed = hand if hand in ("left", "right") else None
    return dict(estimated=guess, confirmed=confirmed, effective=confirmed or guess, reviewed=reviewed,
                source="manual" if confirmed else "motion_heuristic", reliability=reliability,
                evidence=evidence, uncertainty=reasons)
