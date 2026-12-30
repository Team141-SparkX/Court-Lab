"""Choose partitions by participant and class presence before feature preparation."""
from collections import Counter, defaultdict
from itertools import combinations
from random import Random

from .dataset import CONFIG

PARTS = ("train", "validation", "test")


def check(parts):
    for left, right in combinations(parts.values(), 2):
        for field in ("participant", "checksum", "recording_id"):
            if {r[field] for r in left} & {r[field] for r in right}:
                raise ValueError("Split overlap: " + field)


def split(rows, seed):
    groups = defaultdict(list)
    seen = set()
    for row in rows:
        if not row["checksum"] or row["checksum"] in seen:
            raise ValueError("Missing or duplicate checksum")
        seen.add(row["checksum"])
        groups[row["participant"]].append(row)
    ids = sorted(groups)
    n = len(ids)
    if n < 3:
        return {name: [] for name in PARTS}, {"status": "insufficient_participants", "participants": n}
    size = max(1, round(n * 0.15))
    classes = set(CONFIG["classes"].values())
    rng = Random(seed)
    best = None
    for _ in range(300):
        rng.shuffle(ids)
        assignment = (ids[2*size:], ids[size:2*size], ids[:size])
        parts = {key: [r for pid in sorted(pids) for r in groups[pid]]
                 for key, pids in zip(PARTS, assignment)}
        cost = (sum(len(classes - {r["stroke"] for r in values}) for values in parts.values()),
                sum(abs(len(values)/len(rows)-fraction)
                    for values, fraction in zip(parts.values(), (0.7, 0.15, 0.15))))
        if best is None or cost < best[0]:
            best = cost, parts
    cost, parts = best
    check(parts)
    report = dict(status="pilot_only", seed=seed, participant_overlap=0, duplicate_overlap=0)
    for key, values in parts.items():
        counts = Counter(r["stroke"] for r in values)
        report[key] = dict(participants=sorted({r["participant"] for r in values}),
                           recordings=len(values), classes=counts,
                           expertise=Counter(r["expertise"] for r in values),
                           missing_classes=sorted(classes-set(counts)))
    return parts, report

STYLES = ("foreflat", "foreopen")
TARGET = {"beginner": 0, "expert": 1}


def assign(rows, frozen, seed):
    people = {r["participant"]: r["expertise"] for r in rows}
    result = dict(frozen)
    if set(result) - people.keys() or set(result.values()) - set(PARTS):
        raise ValueError("Invalid frozen reservations")
    rng = Random(seed)
    for label in TARGET:
        ids = sorted(p for p in people if people[p] == label)
        free = [p for p in ids if p not in frozen]
        rng.shuffle(free)
        counts = Counter(frozen[p] for p in ids if p in frozen)
        size = max(1, round(len(ids)*0.15))
        goals = dict(zip(PARTS, (len(ids)-2*size, size, size)))
        for p in free:
            part = max(PARTS, key=lambda k: (counts[k] == 0, goals[k]-counts[k]))
            result[p] = part
            counts[part] += 1
    return result


def distribution(rows):
    parts = {k: [r for r in rows if r["split"] == k] for k in PARTS}
    if sum(map(len, parts.values())) != len(rows):
        raise ValueError("Unassigned participant")
    check(parts)
    for field in ("checksum", "recording_id", "git_blob"):
        if len({r[field] for r in rows}) != len(rows):
            raise ValueError("Duplicate " + field)
    report = dict(participant_overlap=0, duplicate_overlap=0, complete=True)
    for part, items in parts.items():
        people = {r["participant"]: r["expertise"] for r in items}
        styles = Counter(r["original_label"] for r in items)
        labels = Counter(r["expertise"] for r in items)
        report[part] = dict(participants=sorted(people), participant_counts=Counter(people.values()),
                            recordings=len(items), styles=styles, expertise=labels,
                            missing_labels=sorted(TARGET.keys()-labels.keys()),
                            missing_styles=sorted(set(STYLES)-styles.keys()))
        report["complete"] &= set(styles) == set(STYLES) and set(labels) == set(TARGET)
    return report
