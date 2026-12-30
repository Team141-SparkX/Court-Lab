"""Optional local inference using the original training modules and trusted release."""
from functools import lru_cache
from hashlib import sha256
import sys
from threading import Lock

import numpy as np

from app.core.config import BACKEND_DIR
from app.schemas.analysis import ModelStatus, Prediction

LOCK = Lock()
CHECKSUM = "c3837a88029981ef285c008916d228a3fdc75e6188a02c90f7944286146d0b63"


def identity(settings):
    if not settings.ml_enabled:
        return "disabled"
    path = settings.ml_model_path
    try:
        if path.name != "forehand_classifier.joblib" or sha256(path.read_bytes()).hexdigest() != CHECKSUM:
            return "unavailable"
        return sha256(b"".join((path.parent/name).read_bytes() for name in
                      ("model_metadata.json","feature_schema.json","class_mapping.json"))).hexdigest()
    except OSError:
        return "unavailable"


@lru_cache(maxsize=2)
def _load(directory, fingerprint):
    source = str(BACKEND_DIR.parent/"ml")
    if source not in sys.path:
        sys.path.insert(0,source)
    from courtlab_training.inference import load_local
    model, meta = load_local(directory)
    if (meta["checksum"] != CHECKSUM or meta["family"] != "svc" or model[-1].kernel != "linear"
            or model[-1].n_features_in_ != 42 or model[0].kw_args["names"] != meta["features"]):
        raise ValueError("Unexpected pipeline")
    return model, meta["model_id"]


def available(settings):
    token = identity(settings)
    if token == "disabled":
        return ModelStatus(status="disabled"), None
    if token != "unavailable":
        try:
            with LOCK:
                model, name = _load(settings.ml_model_path.parent, token)
            return ModelStatus(status="available", model_id=name), model
        except Exception:
            pass
    return ModelStatus(status="model_unavailable"), None


def extract(pose, record):
    from courtlab_data.features import features
    from courtlab_data.preprocessing import normalise, resample
    seq = normalise(pose,record.summary.reliability)
    fixed = resample(seq,32,150)
    return features(seq,record,150), fixed


def predict(settings, pose, record, status):
    info, model = available(settings)
    if model is None:
        return Prediction(status=info.status,message="Experimental classification is disabled." if
                          info.status == "disabled" else "Movement classification is currently unavailable.")
    if (pose.frame_step != 1 or pose.frames_processed != pose.total_frames
            or (settings.measurement_min_visibility, settings.measurement_min_separation_ratio,
                settings.measurement_max_wrist_gap_ms) != (.6,.025,200)):
        return Prediction(status="incompatible_input",message="This recording uses different sampling or visibility settings.")
    unavailable = Prediction(status="insufficient_data",message="A clearer single forehand is needed for classification.")
    if pose.detection_rate < .6 or status not in ("partial","completed") or pose.frames_processed < 5:
        return unavailable
    try:
        values, fixed = extract(pose,record)
        if values.shape != (44,) or np.isfinite(values[2:]).sum() < 34 or fixed["mask"].mean() < .6:
            return unavailable
        code = int(model.predict(values[None,:])[0])
        label = ("beginner","expert")[code]
        warnings = ["experimental_group_pattern","recording_conditions_may_differ"]
        if not np.isfinite(values).all():
            warnings.append("missing_features_imputed")
        return Prediction(status=label+"_pattern", model_id=info.model_id, warnings=warnings,
                          message=f"Your recorded movement shares characteristics with the {label}-labelled "
                                  "THETIS group. This does not grade your technique.")
    except Exception:
        return Prediction(status="model_unavailable",message="Movement classification is currently unavailable.")
