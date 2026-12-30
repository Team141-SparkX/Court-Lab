"""Class 1 is the positive class. Repeated recordings are clustered by participant."""
import numpy as np
from . import SEED


def basic(y, pred):
    matrix = np.bincount(2*np.asarray(y,dtype=int)+np.asarray(pred,dtype=int), minlength=4).reshape(2,2)
    support, assigned, tp = matrix.sum(1), matrix.sum(0), matrix.diagonal()
    precision = tp/np.maximum(assigned,1)
    recall = tp/np.maximum(support,1)
    f1 = 2*tp/np.maximum(support+assigned,1)
    return dict(accuracy=float(tp.sum()/len(y)), balanced_accuracy=float(recall.mean()),
                macro_f1=float(f1.mean()), weighted_f1=float(np.average(f1,weights=support)),
                precision=precision.tolist(), recall=recall.tolist(), f1=f1.tolist(),
                support=support.tolist(), confusion=matrix.tolist(), correct=int(tp.sum()), total=len(y))


def metrics(y, pred, scores):
    from sklearn.metrics import average_precision_score, roc_auc_score
    result = basic(y,pred)
    if len(np.unique(y)) == 2:
        result.update(roc_auc=float(roc_auc_score(y,scores)), average_precision=float(average_precision_score(y,scores)))
    return result


def aggregate(y, scores, groups, threshold):
    truth, means = [], []
    for pid in np.unique(groups):
        idx = groups == pid
        if len(set(y[idx])) != 1:
            raise ValueError("Conflicting participant labels")
        truth.append(y[idx][0])
        means.append(scores[idx].mean())
    return np.array(truth), (np.array(means) >= threshold).astype(int), np.array(means)


def interval(y, pred, groups):
    rng = np.random.default_rng(SEED)
    clusters = [np.flatnonzero(groups == p) for p in np.unique(groups)]
    samples = []
    for _ in range(1000):
        ids = np.concatenate([clusters[j] for j in rng.integers(len(clusters), size=len(clusters))])
        if len(set(y[ids])) == 2:
            m = basic(y[ids], pred[ids])
            samples.append([m["accuracy"],m["macro_f1"]])
    return dict(draws=len(samples), **dict(zip(("accuracy","macro_f1"),np.percentile(samples,[2.5,97.5],axis=0).T.tolist())))


def evaluate(model, data, bootstrap=False):
    X, y = data.X, data.y
    pred = model.predict(X)
    if hasattr(model,"predict_proba"):
        scores, threshold = model.predict_proba(X)[:,1], .5
    else:
        scores, threshold = model.decision_function(X), 0.
    people = aggregate(y,scores,data.groups,threshold)
    result = dict(recording=metrics(y,pred,scores), participant=metrics(*people), styles={})
    for style in np.unique(data.styles):
        idx = data.styles == style
        result["styles"][str(style)] = metrics(y[idx],pred[idx],scores[idx])
    if bootstrap:
        result["recording_ci95"] = interval(y,pred,data.groups)
        result["participant_ci95"] = interval(*people[:2], np.arange(len(people[0])))
    return result, scores

def majority_reference(train, valid, splits):
    """Analytic check of most_frequent, independent of the fitted sklearn experiment."""
    scores = []
    for fit, held in splits:
        code = np.bincount(train.y[fit]).argmax()
        scores.append(basic(train.y[held],np.full(len(held),code)))
    code = int(np.bincount(train.y).argmax())
    pred = np.full_like(valid.y,code)
    y,player_pred,_ = aggregate(valid.y,pred,valid.groups,.5)
    return dict(majority=code,folds=scores,mean=float(np.mean([s["macro_f1"] for s in scores])),
                std=float(np.std([s["macro_f1"] for s in scores])),recording=basic(valid.y,pred),
                participant=basic(y,player_pred))
