"""Export the training-only fit exactly as validated. No post-selection refit."""
from datetime import datetime, timezone
import numpy as np
from courtlab_data.dataset import write
from courtlab_data.forehand import read
from courtlab_data.splits import TARGET
from . import MODELS, VERSION, SEED
from .models import SCHEMA, VIEWS
from .inference import versions, digest, load_local


def export(model, selected, audit, valid, directory=MODELS):
    import joblib
    directory.mkdir(parents=True,exist_ok=True)
    path = directory/"forehand_classifier.joblib"
    joblib.dump(model,path,compress=3)
    write(directory/"class_mapping.json",TARGET)
    write(directory/"feature_schema.json",SCHEMA)
    meta = dict(model_id="thetis-forehand-"+digest(path)[:12], version=VERSION,
                timestamp=datetime.now(timezone.utc).isoformat(), versions=versions(),
                seed=SEED, schema=SCHEMA, features=VIEWS["movement"], preprocessing=VERSION,
                family=selected["family"], hyperparameters=selected["params"], checksum=digest(path),
                fingerprint=audit["fingerprint"],revision=audit["revision"],validation=selected["validation"],
                training_players=len(audit["split"]["train"]["participants"]),test=None,
                deployment_ready=False, beats_dummy=selected["beats_dummy"],
                handedness="Bilateral features, no dominant-hand assumption",
                limitations="Small simulated THETIS cohort. Participant labels cannot grade a stroke. Private research only.",
                decision="Estimator predict. Per player mean expert probability >= 0.5 or mean SVC margin >= 0.")
    write(directory/"model_metadata.json",meta)
    write(directory/"evaluation_metrics.json",dict(validation=meta["validation"],test=None))
    expected = model.predict(valid.X)
    write(directory/"validation_predictions.json",expected.tolist())
    restored = verify(valid,audit,directory)
    np.testing.assert_array_equal(expected,restored.predict(valid.X))
    card = (f"# THETIS forehand expertise experiment\n\n{meta['family']} fitted on {meta['training_players']} "
            f"training participants. Validation macro F1 {meta['validation']['recording']['macro_f1']:.3f}. "
            f"Beats dummy on both comparisons {meta['beats_dummy']}.\n\n{meta['decision']}\n\n"
            f"{meta['limitations']} No deployment or distribution clearance. "
            "See evaluation_metrics.json for held-out status and MODEL_TRAINING.md for methodology.\n")
    (directory/"model_card.md").write_text(card,encoding="utf8")


def verify(valid,audit,directory=MODELS):
    model,meta = load_local(directory)
    if meta["fingerprint"] != audit["fingerprint"]:
        raise ValueError("Dataset fingerprint changed")
    np.testing.assert_array_equal(model.predict(valid.X),read(directory/"validation_predictions.json"))
    return model
