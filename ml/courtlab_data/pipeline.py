from collections import Counter, defaultdict
import json

import cv2
import numpy as np

from app.computer_vision.skeleton_renderer import reliable_points, render_skeleton
from app.computer_vision.video_processor import open_video
from app.core.config import Settings

from .dataset import CONFIG, DATA, REPORTS, ROOT, catalog, destination, validate_manifest, write
from .features import SCHEMA, features
from .preprocessing import measurements, normalise, poses, quality, resample, validate
from .references import build, eligible, evaluate, verify_profile
from .splits import split


def preview(row, pose, seq, threshold):
    path = REPORTS / row["recording_id"]
    with open_video(destination(row)) as cap:
        for frame in pose.frames:
            ok, image = cap.read()
            if not ok:
                break
            points = reliable_points(frame.landmarks, threshold)
            if points:
                cv2.imwrite(str(path.with_suffix(".jpg")), render_skeleton(image, points))
                break
    wrist = seq["xy"][:, [15, 16]]
    write(path.with_suffix(".json"), dict(times=seq["times"].tolist(),
          wrist_xy=np.where(np.isfinite(wrist), wrist, None).tolist()))


def reserve(rows, seed):
    plan = DATA / "manifests/reserved.json"
    parts, report = split(rows, seed)
    assignment = {r["participant"]: key for key, values in parts.items() for r in values}
    if plan.exists() and json.loads(plan.read_text()) != assignment:
        raise ValueError("Participant assignment differs from frozen split. Preserve the reserved cohort.")
    if assignment:
        write(plan, assignment)
    write(REPORTS / "splits.json", report)
    return parts


def process(rows, length, seed):
    settings = Settings()
    validate_manifest(rows)
    if not rows or len(rows) > 24:
        raise ValueError("Expected a nonempty pilot of at most 24 recordings")
    known = {item["filename"]: item for item in catalog()}
    for row in rows:
        official = known.get(row["filename"])
        if not official or any(official[k] != row[k] for k in ("bytes", "git_blob")):
            raise ValueError("Recording does not match pinned catalog")
    available = [row for row in rows if destination(row).is_file()]
    valid = validate(available)
    write(DATA / "manifests/validated.json", rows)
    write(REPORTS / "validation.json", dict(accepted=len(valid), rejected=len(available)-len(valid),
          missing=len(rows)-len(available),
          classes=Counter(r["stroke"] for r in valid), participants=Counter(r["participant"] for r in valid),
          expertise=Counter(r["expertise"] for r in valid),
          durations=[r["video"]["duration_seconds"] for r in valid],
          errors={r["filename"]: r["error"] for r in rows if "error" in r}))
    if len(available) != len(rows):
        status = "incomplete_download" if available else "insufficient_reference_data"
        write(REPORTS / "references.json", dict(status=status, profiles=[], reason="missing_recordings"))
        print(status, "No split reserved until all selected recordings are available.")
        return
    if not valid:
        write(REPORTS / "references.json", dict(status="insufficient_reference_data",
                                                profiles=[], reason="no_valid_recordings"))
        print("insufficient_reference_data")
        return
    if settings.reference_profile_dir == (ROOT / "artifacts/references").resolve():
        raise ValueError("Keep experimental profiles outside the application catalog")
    parts = reserve(valid, seed)
    assignments = {r["participant"]: k for k, values in parts.items() for r in values}
    metadata = DATA / "manifests/reviews.json"
    reviews = json.loads(metadata.read_text(encoding="utf-8-sig")) if metadata.exists() else {}
    cohorts = defaultdict(lambda: defaultdict(list))
    output = DATA / "processed"
    write(output / "feature_schema.json", SCHEMA)
    index = []
    write(output / "index.json", index)
    write(output / "run.json", dict(config=CONFIG, length=length, seed=seed,
          measurement_visibility=settings.measurement_min_visibility,
          separation_ratio=settings.measurement_min_separation_ratio,
          scoring_policy=settings.scoring_policy.model_dump()))
    for row in valid:
        rid = row["recording_id"]
        partition = assignments.get(row["participant"], "unassigned")
        print(rid, partition, flush=True)
        review = reviews.get("recordings", {}).get(rid, {})
        hand = review.get("handedness") if (review.get("confirmed") is True and review.get("evidence")
                and review.get("checksum") == row["checksum"]) else None
        hand = hand if hand in ("left", "right") else "unknown"
        entry = dict(recording_id=rid, participant=row["participant"], split=partition,
                     original_label=row["original_label"], stroke=row["stroke"], handedness=hand,
                     expertise=row["expertise"], checksum=row["checksum"])
        index.append(entry)
        try:
            pose = poses(row, settings)
            source, record = measurements(pose, settings)
            seq = normalise(pose, record.summary.reliability)
            fixed = resample(seq, length, CONFIG["max_gap_ms"])
            values = features(seq, record, CONFIG["max_gap_ms"])
            entry.update(quality(pose, seq, hand), pose_cache=str(pose.video_id), model=pose.model,
                         usable=bool(fixed["mask"].any()), shape=list(fixed["xy"].shape))
            target = output / f"{rid}.npz"
            temporary = target.with_suffix(".tmp")
            with temporary.open("wb") as handle:
                np.savez_compressed(handle, **fixed, features=values,
                                feature_mask=np.isfinite(values), original_xy=seq["xy"],
                                original_times=seq["times"], original_visibility=seq["visibility"],
                                original_confidence=seq["confidence"], original_mask=seq["mask"])
            temporary.replace(target)
            if partition != "test":
                preview(row, pose, seq, settings.measurement_min_visibility)
            key = eligible(row, partition, reviews.get("recordings", {}))
            if key and entry["usable"]:
                ev = evaluate(source, record, hand, settings)
                cohorts[key][partition].append((row["participant"], ev))
            else:
                entry["reference_exclusion"] = "ineligible_partition_label_review_or_pose"
        except (ValueError, OSError, cv2.error) as error:
            entry.update(error=str(error), usable=False)
        write(output / "index.json", index)
    write(REPORTS / "pose.json", index)
    profiles, details = [], {}
    write(REPORTS / "references.json", dict(status="pending", profiles=[]))
    for key, cohort in cohorts.items():
        training = cohort["train"]
        profile, report = build(key, training, settings.scoring_policy, reviews.get("resolutions", {}))
        details["-".join(key)] = dict(metrics=report)
        if profile:
            details["-".join(key)]["verification"] = verify_profile(
                profile, key, report, training, cohort["validation"], settings.scoring_policy)
            write(ROOT / "artifacts/references" / (profile.profile_id+".json"), profile.model_dump(mode="json"))
            profiles.append(profile.profile_id)
    status = "experimental" if profiles else "insufficient_reference_data"
    write(REPORTS / "references.json", dict(status=status, profiles=profiles, groups=details))
    print(status, profiles)
