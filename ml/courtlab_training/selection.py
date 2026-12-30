"""Development only. Never accepts a test partition."""
from time import perf_counter
import numpy as np

from courtlab_data.dataset import write
from . import SEED
from .evaluation import basic, evaluate
from .models import pipeline, GRIDS, VIEWS, SCHEMA

ORDER = ["logistic","svc","extra","forest"]


def choose(results):
    candidates = [r for r in results if r["view"] == "movement" and r["family"] in ORDER]
    for row in candidates:
        row["selection_score"] = (row["mean"]+row["validation"]["recording"]["macro_f1"])/2
    best = max(r["selection_score"] for r in candidates)
    near = [r for r in candidates if r["selection_score"] >= best-.01]
    return min(near, key=lambda r: (ORDER.index(r["family"]),r["std"]))


def tune(data, folds, family, view, quick):
    from sklearn.model_selection import ParameterGrid
    grid = list(ParameterGrid(GRIDS[family]))
    if quick:
        grid = grid[:1]
        if family in ("forest","extra"):
            grid[0]["n_estimators"] = 10
    results = []
    for params in grid:
        scores = []
        for fit, valid in folds:
            model = pipeline(family, view, params).fit(data.X[fit],data.y[fit])
            scores.append(basic(data.y[valid],model.predict(data.X[valid])))
        f1 = [m["macro_f1"] for m in scores]
        results.append(dict(params=params, folds=scores, mean=float(np.mean(f1)), std=float(np.std(f1)),
                            balanced=float(np.mean([m["balanced_accuracy"] for m in scores])),
                            min_recall=float(np.min(np.mean([m["recall"] for m in scores],axis=0)))))
    return max(results,key=lambda r:(r["mean"],r["balanced"],r["min_recall"],-r["std"])), results


def explain(name):
    descriptions = {"speed_difference":"difference between median left and right wrist speeds",
                    "speed_median":"median wrist speed", "speed_p90":"90th percentile wrist speed",
                    "displacement":"wrist distance between first and last sample",
                    "peak_fraction":"relative timing of peak wrist speed",
                    "x_range":"horizontal spread (90th minus 10th percentile)",
                    "y_range":"vertical spread (90th minus 10th percentile)",
                    "height":"median height relative to hips", "p10":"10th percentile",
                    "p90":"90th percentile", "median":"median"}
    for key, text in descriptions.items():
        if name.endswith("_"+key):
            return name.removesuffix("_"+key).replace("_"," ")+" - "+text
    return name.replace("_"," ")


def compare(train, valid, splits, report, quick=False):
    from sklearn.inspection import permutation_importance
    results, models = [], {}
    for view in VIEWS:
        for family in GRIDS:
            if family == "dummy" and view != "movement":
                continue
            print(f"{len(results)+1}/13 {view} {family}",flush=True)
            best, grid = tune(train,splits,family,view,quick)
            write(report/f"{view}_{family}.json",grid)
            model = pipeline(family,view,best["params"]).fit(train.X,train.y)
            start = perf_counter()
            predictions = model.predict(valid.X)
            elapsed = (perf_counter()-start)*1000/len(predictions)
            row = dict(**best,family=family,view=view,ms_per_row=elapsed,
                       training=basic(train.y,model.predict(train.X)), validation=evaluate(model,valid)[0])
            estimator = model[-1]
            if family in ("forest","extra","logistic"):
                weights = estimator.coef_[0] if family == "logistic" else estimator.feature_importances_
                row["weights"] = dict(zip(VIEWS[view], weights.tolist()))
            results.append(row)
            models[view,family] = model
            print("CV",round(row["mean"],4),"validation",round(row["validation"]["recording"]["macro_f1"],4))
    selected = choose(results)
    model = models["movement",selected["family"]]
    selected["validation"], scores = evaluate(model,valid,bootstrap=True)
    dummy = results[0]
    selected["beats_dummy"] = (selected["mean"] > dummy["mean"] and
        selected["validation"]["recording"]["macro_f1"] > dummy["validation"]["recording"]["macro_f1"])
    importance = permutation_importance(model,valid.X,valid.y,scoring="f1_macro",n_repeats=3 if quick else 30,
                                        random_state=SEED,n_jobs=1)
    ranked = [dict(name=SCHEMA[i],mean=float(importance.importances_mean[i]),
                   std=float(importance.importances_std[i]), explanation=explain(SCHEMA[i]))
              for i in np.argsort(-importance.importances_mean) if SCHEMA[i] in VIEWS["movement"]]
    write(report/"comparison.json",results)
    write(report/"importance.json",ranked)
    write(report/"selected.json",selected)
    review_table(report, results, selected, ranked)
    return model, selected, results, ranked, scores


def review_table(directory, results, selected, ranked):
    """Human-readable validation record alongside machine-readable fold details."""
    lines = ["# Development comparison", "",
             "Class order is beginner, expert. The final test remains reserved.", "",
             "| View | Family | CV macro F1 (SD) | Accuracy | Balanced | Macro F1 | Correct players | Matrix | Parameters |",
             "|---|---|---:|---:|---:|---:|---:|---|---|"]
    for row in results:
        m = row["validation"]["recording"]
        p = row["validation"]["participant"]
        lines.append(f"| {row['view']} | {row['family']} | {row['mean']:.3f} ({row['std']:.3f}) "
                     f"| {m['accuracy']:.3f} | {m['balanced_accuracy']:.3f} | {m['macro_f1']:.3f} "
                     f"| {p['correct']}/{p['total']} | {m['confusion']} | {row['params']} |")
    lines += ["",f"Selected movement family **{selected['family']}**. "
              f"Exceeds the majority baseline in both comparisons {selected['beats_dummy']}. "
              "Private research only. This comparison cannot certify stroke quality.", "",
              "## Validation permutation importance", "",
              "| Feature | Mean macro F1 loss | SD | Interpretation |","|---|---:|---:|---|"]
    for row in ranked[:10]:
        lines.append(f"| {row['name']} | {row['mean']:.4f} | {row['std']:.4f} | {row['explanation']} |")
    (directory/"validation.md").write_text("\n".join(lines)+"\n",encoding="utf8")
