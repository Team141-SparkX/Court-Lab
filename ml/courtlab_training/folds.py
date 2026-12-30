"""Stratify people directly. Each training participant contributes six recordings."""
import numpy as np
from . import SEED


def folds(data):
    if set(data.groups[data.y == 0]) & set(data.groups[data.y == 1]):
        raise ValueError("Conflicting participant labels")
    rng = np.random.default_rng(SEED)
    buckets = [[] for _ in range(5)]
    offset = 0
    for label in (0,1):
        people = np.unique(data.groups[data.y == label])
        if len(people) < 5:
            raise ValueError("Need five players per class")
        for i, player in enumerate(rng.permutation(people)):
            buckets[(offset+i)%5].append(player)
        offset += len(people)
    splits, reports = [], []
    for people in buckets:
        held = np.isin(data.groups, people)
        fit, valid = np.flatnonzero(~held), np.flatnonzero(held)
        if set(data.groups[fit]) & set(data.groups[valid]) or any(set(data.y[k]) != {0,1} for k in (fit,valid)):
            raise ValueError("Invalid grouped fold")
        splits.append((fit,valid))
        def describe(index):
            return dict(players=len(np.unique(data.groups[index])), rows=len(index),
                        counts=np.bincount(data.y[index], minlength=2).tolist())
        reports.append(dict(fit=describe(fit), held=describe(valid), overlap=0, participants=sorted(people)))
    if not np.array_equal(np.sort(np.concatenate([v for _,v in splits])), np.arange(len(data.y))):
        raise ValueError("Repeated or missing participants across folds")
    return splits, reports
