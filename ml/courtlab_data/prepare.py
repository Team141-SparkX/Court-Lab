"""Stream local recordings, independently audit experimental references."""
from collections import Counter, defaultdict
import os
from time import monotonic

os.environ.setdefault("GLOG_minloglevel", "1")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "1")

import cv2
import numpy as np

from app.core.config import Settings
from app.computer_vision.skeleton_renderer import CONNECTIONS
from . import references as refs
from .arrays import export
from .dataset import CONFIG, DATA, ROOT, destination, write
from .features import features
from .forehand import OUT, REPORT, read
from .hand import estimate
from .preprocessing import measurements, normalise, poses, quality, resample, validate
from .splits import STYLES


def sample(row, item, settings, length, review):
    pose = poses(row, settings)
    source, record = measurements(pose, settings)
    seq = normalise(pose, record.summary.reliability)
    fixed = resample(seq, length, CONFIG["max_gap_ms"])
    values = features(seq, record, CONFIG["max_gap_ms"])
    hand = estimate(seq, review, row["checksum"])
    item.update(quality(pose, seq, hand["effective"]), hand=hand, fps=pose.fps,
                missing_features=int(np.isnan(values).sum()), pose_cache=str(pose.video_id))
    if not fixed["mask"].any() or not np.isfinite(values[2:]).any():
        raise ValueError("No usable movement features")
    path = OUT / (row["recording_id"]+".npz")
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as handle:
        np.savez_compressed(handle, **fixed, features=values, feature_mask=np.isfinite(values),
                            checksum=row["checksum"])
    tmp.replace(path)
    item["usable"] = True
    return source, record


def reference_report(entries, cohorts, settings, resolutions):
    policy = settings.scoring_policy
    profiles, groups = [], {}
    counts = Counter(reason for item in entries for reason in item["exclusions"])
    directory = ROOT / "artifacts/references/forehand"
    for style in STYLES:
        if not any(k[0] == style for k in cohorts):
            groups[style] = dict(recordings=0, participants=0, metrics={
                r.rule_id: dict(reasons=refs.prerequisites(r, 0, 0, policy, resolutions))
                for r in refs.registry.RULES if r.eligible})
    for key, training in cohorts.items():
        detail = groups["-".join(key)] = dict(recordings=len(training),
                                               participants=len({p for p, _ in training}))
        try:
            profile, metrics = refs.build(key, training, policy, resolutions)
            detail["metrics"] = metrics
            if profile:
                if settings.reference_profile_dir.resolve() in (directory.resolve(), *directory.resolve().parents):
                    raise ValueError("Production reference path collision")
                detail["verification"] = refs.verify_profile(profile, key, metrics, training, [], policy)
                write(directory / (profile.profile_id+".json"), profile.model_dump(mode="json"))
                profiles.append(profile.profile_id)
        except Exception as error:
            detail["error"] = str(error)
            counts["incompatible_algorithm_version" if "Incompatible reference" in str(error)
                   else "reference_failure"] += 1
    metrics = Counter(reason for group in groups.values() for metric in group.get("metrics", {}).values()
                      for reason in metric.get("reasons", []))
    return dict(status="experimental" if profiles else "insufficient_reference_data", profiles=profiles,
                groups=groups, recording_exclusions=counts, metric_exclusions=metrics,
                min_samples=policy.min_samples, min_players=max(2, policy.min_players))


def charts(entries):
    train = [r for r in entries if r["split"] == "train" and r["usable"]]
    if not train:
        return
    chart = np.full((60+24*len(train), 640, 3), 250, np.uint8)
    cv2.putText(chart, "Training - detected poses / valid landmarks", (10, 24), 0, .6, (40,40,40))
    examples = {}
    for i, item in enumerate(train):
        examples.setdefault((item["expertise"], item["original_label"]), item)
        y = 44+i*24
        cv2.putText(chart, item["recording_id"], (10,y+8), 0, .45, (40,40,40))
        for j, ratio in enumerate((item["pose_coverage"], 1-item["invalid_fraction"])):
            x = 180+220*j
            cv2.rectangle(chart, (x,y), (x+int(200*ratio),y+9), (160,115,30) if j else (85,150,60), -1)
    cv2.imwrite(str(REPORT/"coverage.png"), chart)
    for item in examples.values():
        with np.load(OUT/(item["recording_id"]+".npz")) as data:
            xy = data["xy"]
        sheet = np.full((300, 1200, 3), 245, np.uint8)
        for j, index in enumerate(np.linspace(0,len(xy)-1,6,dtype=int)):
            tile = sheet[:, j*200:(j+1)*200]
            points = xy[index]*48 + [100,155]
            for a,b in CONNECTIONS:
                if np.isfinite(points[[a,b]]).all():
                    cv2.line(tile, tuple(points[a].astype(int)), tuple(points[b].astype(int)), (135,80,20), 3)
            cv2.putText(tile, str(index), (10,22), 0, .5, (40,40,40))
        cv2.imwrite(str(REPORT/(item["recording_id"]+".png")), sheet)


def process(rows, plan, length):
    settings = Settings()
    write(OUT/"dataset_summary.json", dict(ready=False, status="processing"))
    write(REPORT/"references.json", dict(status="pending"))
    reviews = {}
    try:
        reviews = read(DATA/"manifests/reviews.json", {})
        if not isinstance(reviews, dict) or not isinstance(reviews.get("recordings", {}), dict):
            raise ValueError("Invalid reviews")
        if not isinstance(reviews.get("resolutions", {}), dict):
            reviews["resolutions"] = {}
            reviews["error"] = "Invalid resolutions"
    except (ValueError, OSError) as error:
        reviews = {"error": str(error)}
    local = [r for r in rows if destination(r).is_file()]
    entries, cohorts = [], defaultdict(list)
    start = monotonic()
    for i, row in enumerate(local, 1):
        rid = row["recording_id"]
        item = {k: row[k] for k in ("participant","expertise","recording_id","original_label","git_blob")}
        item.update(split=plan["participants"][row["participant"]], usable=False)
        entries.append(item)
        review = reviews.get("recordings", {}).get(rid, {})
        if not isinstance(review, dict):
            review = {}
        try:
            if not validate([row]):
                raise ValueError(row["error"])
            item["checksum"] = row["checksum"]
            source, record = sample(row, item, settings, length, review)
        except Exception as error:
            item["error"] = f"{type(error).__name__}: {error}"
        reasons = item["exclusions"] = refs.exclusions(item, review, settings.evaluation_min_coverage)
        if not reasons:
            try:
                key = refs.group(row, {rid: review})
                ev = refs.evaluate(source, record, key[1], settings)
                if (ev.algorithm_version != refs.evaluator.VERSION or ev.registry_version != refs.rules.VERSION
                        or ev.phase_algorithm != refs.phase_service.VERSION or ev.measurement_schema != 1):
                    reasons.append("incompatible_algorithm_version")
                elif ev.status not in ("completed", "partial"):
                    reasons.append("unreliable_measurements")
                else:
                    cohorts[key].append((row["participant"], ev))
            except Exception as error:
                reasons.append("unreliable_measurements")
                item["reference_error"] = str(error)
        elapsed = monotonic()-start
        print(f"{i}/{len(local)} {100*i/len(local):.1f}% {rid} elapsed {elapsed:.1f}s "
              f"ETA {elapsed*(len(local)-i)/i:.1f}s", item.get("error",""), flush=True)
        write(REPORT/"recordings.json", entries)
    write(REPORT/"recordings.json", entries)
    write(DATA/"manifests/forehand_validated.json", local)
    summary = export(OUT, entries, plan, length, len(rows))
    summary.update(hands=Counter(r["hand"]["estimated"] for r in entries if "hand" in r),
                   failures={r["recording_id"]:r["error"] for r in entries if "error" in r},
                   missing_ids=[r["recording_id"] for r in rows if r not in local])
    for key in ("pose_coverage", "invalid_fraction", "fps"):
        values = [r[key] for r in entries if key in r and r["split"] == "train"]
        if values:
            summary["training_"+key] = [min(values), float(np.median(values)), max(values)]
    training = [r for r in entries if r["split"] == "train" and "visibility" in r]
    summary["training_visibility"] = {}
    for landmark in sorted({k for r in training for k in r["visibility"]}):
        values = [r["visibility"][landmark] for r in training if r["visibility"][landmark] is not None]
        summary["training_visibility"][landmark] = dict(observed=len(values),
            median=float(np.median(values)) if values else None)
    write(REPORT/"quality.json", summary)
    report = reference_report(entries, cohorts, settings, reviews.get("resolutions", {}))
    if "error" in reviews:
        report["review_error"] = reviews["error"]
    write(REPORT/"references.json", report)
    charts(entries)
    print(summary["usable"], "usable,", summary["missing"], "missing, ready =", summary["ready"], report["status"])
