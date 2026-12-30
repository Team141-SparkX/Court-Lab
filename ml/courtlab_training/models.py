"""Fixed feature views and bounded searches. All numeric transformations live in the pipeline."""
import numpy as np
from courtlab_data.features import SCHEMA
from . import SEED

CONDITIONS = ["duration_s", "coverage"]
VIEWS = {"movement":[n for n in SCHEMA if n not in CONDITIONS], "all":SCHEMA, "conditions":CONDITIONS}
WEIGHTS = [None, "balanced"]
TREES = dict(n_estimators=[200,400], max_depth=[None,5,10], min_samples_leaf=[2,4],
             max_features=["sqrt"], class_weight=WEIGHTS)
GRIDS = {
    "dummy":dict(strategy=["most_frequent"]),
    "logistic":dict(C=[.1,1,10], class_weight=WEIGHTS, max_iter=[3000]),
    "svc":dict(kernel=["linear","rbf"], C=[.1,1,10], gamma=["scale"], class_weight=WEIGHTS),
    "forest":TREES, "extra":TREES,
}


def select_numeric(X, names):
    X = np.asarray(X, dtype=float)
    if X.ndim != 2 or X.shape[1] != len(SCHEMA):
        raise ValueError("Expected original 44 features in schema order")
    values = X[:,[SCHEMA.index(n) for n in names]]
    return np.where(np.isfinite(values), values, np.nan)


def pipeline(family, view, params):
    from sklearn.dummy import DummyClassifier
    from sklearn.ensemble import RandomForestClassifier, ExtraTreesClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import SVC
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler

    cls = dict(dummy=DummyClassifier, forest=RandomForestClassifier, extra=ExtraTreesClassifier,
               logistic=LogisticRegression, svc=SVC)[family]
    steps = [("features", FunctionTransformer(select_numeric, kw_args={"names":VIEWS[view]})),
             ("impute", SimpleImputer(strategy="median", keep_empty_features=True))]
    if family in ("logistic","svc"):
        steps.append(("scale", StandardScaler()))
    steps.append(("model", cls(random_state=SEED, **params)))
    return Pipeline(steps)
