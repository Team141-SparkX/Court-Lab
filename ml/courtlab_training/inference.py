"""Only open locally trained, trusted pipelines. A checksum is not authentication."""
from hashlib import sha256
from importlib.metadata import version
import platform
import numpy as np

from courtlab_data.forehand import read
from courtlab_data.splits import TARGET
from . import VERSION, MODELS
from .models import SCHEMA, VIEWS, select_numeric


def versions():
    return {"python":platform.python_version(), **{p:version(p) for p in
            ("numpy","scipy","scikit-learn","joblib","matplotlib","threadpoolctl")}}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load_local(directory=MODELS):
    path = directory/"forehand_classifier.joblib"
    if not path.is_file():
        raise FileNotFoundError("Train a full local model first")
    meta = read(directory/"model_metadata.json")
    if (not meta or meta["version"] != VERSION or meta["preprocessing"] != VERSION
            or meta["features"] != VIEWS["movement"] or meta["schema"] != SCHEMA
            or read(directory/"feature_schema.json") != SCHEMA or read(directory/"class_mapping.json") != TARGET
            or meta["checksum"] != digest(path) or meta["versions"] != versions()):
        raise ValueError("Incompatible local model, environment, schema or checksum")
    import joblib
    return joblib.load(path), meta


def predict(features, names, directory=MODELS):
    if list(names) != SCHEMA:
        raise ValueError("Missing, unexpected or reordered features")
    X = np.asarray(features,dtype=float)
    if X.shape != (44,):
        raise ValueError("Expected one 44-element feature vector")
    X = X[None,:]
    if not np.isfinite(select_numeric(X,VIEWS["movement"])).any():
        raise ValueError("No valid movement measurements")
    model, meta = load_local(directory)
    code = int(model.predict(X)[0])
    label = list(TARGET)[code]
    result = dict(predicted_class=code,predicted_label=label,model_version=meta["version"],experimental=True,
                  interpretation=f"Movement resembles the {label}-labelled THETIS group. This does not grade technique.")
    if hasattr(model,"predict_proba"):
        result["uncalibrated_probabilities"] = dict(zip(TARGET,model.predict_proba(X)[0].tolist()))
    else:
        result["expert_decision_score"] = float(model.decision_function(X)[0])
    return result
