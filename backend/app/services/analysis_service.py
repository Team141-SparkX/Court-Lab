"""Single-instance, bounded analysis jobs. Progress reflects real stage transitions."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

from fastapi import HTTPException

from app.schemas.analysis import Coverage, Playback, Progress, Results, Similarity, Snapshot
from app.schemas.video import VideoMetadata
from app.services import (evaluation_service, feedback_service, measurement_service, overlay_service,
                          phase_service, pose_service, prediction_service, video_service)

STAGES = {
    "queued": (0,"Waiting for analysis."),
    "validation": (5,"Checking your recording."),
    "pose": (15,"Detecting body landmarks."),
    "overlay": (35,"Rendering the skeleton video."),
    "measurements": (55,"Calculating movement measurements."),
    "phases": (65,"Finding forehand phases."),
    "evaluation": (75,"Reviewing the movement."),
    "classification": (85,"Checking movement patterns."),
    "feedback": (95,"Preparing your feedback."),
}
MESSAGES = {
    "completed":"Analysis complete.",
    "partial":"Some phases, measurements or the skeleton video were unavailable.",
    "insufficient_data":"We could not identify one clear swing. Record one forehand with your full body visible.",
}


def original(uid, s):
    path = s.upload_dir / f"{uid}.mp4"
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404,"Video not found.")
    return path


def location(uid, s, name):
    path = s.analysis_output_dir / f"{uid}.{name}.json"
    if path.is_symlink() or path.resolve().parent != s.analysis_output_dir:
        raise HTTPException(500,"Invalid analysis location.")
    return path


def save(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile("w",encoding="utf8",dir=path.parent,delete_on_close=False) as f:
        f.write(value.model_dump_json())
        f.close()
        Path(f.name).replace(path)


def status(uid, state):
    s = state.settings
    original(uid,s)
    path = location(uid,s,"status")
    with state.analysis_lock:
        if not path.exists():
            return Progress(video_id=uid,status="uploaded",progress=0,current_stage="uploaded",message="Ready for analysis.")
        try:
            item = Progress.model_validate_json(path.read_bytes(),strict=True)
            if item.video_id != uid:
                raise ValueError
            if item.status in ("queued","processing") and uid not in state.analysis_jobs:
                item.status = "failed"
                item.message = "Processing was interrupted. Request analysis again."
                save(path,item)
            return item
        except (ValueError,OSError):
            raise HTTPException(500,"Unable to read analysis status. Retry analysis.") from None


def queue(uid,hand,state):
    s = state.settings
    original(uid,s)
    item = Progress(video_id=uid,handedness=hand,status="queued",progress=0,
                    current_stage="queued",message=STAGES["queued"][1])
    with state.analysis_lock:
        if uid in state.analysis_jobs:
            raise HTTPException(409,"Analysis already running for this video.")
        capacity = 1 if s.app_env == "production" else s.max_concurrent_pose_analyses + 2
        if len(state.analysis_jobs) >= capacity:
            raise HTTPException(429,"Analysis busy. Please retry shortly.")
        try:
            save(location(uid,s,"status"),item)
        except OSError:
            raise HTTPException(500,"Unable to save analysis status.") from None
        state.analysis_jobs.add(uid)
    return item


def stamp(path):
    if path.is_symlink() or not path.is_file():
        return "missing"
    stat = path.stat()
    return f"{stat.st_size}-{stat.st_mtime_ns}"


def inputs(uid,s,hand):
    settings = {k:getattr(s,k) for k in type(s).model_fields
                if k.startswith(("measurement_","phase_","evaluation_","pose_","overlay_"))}
    return dict(video=stamp(original(uid,s)), detector=stamp(s.pose_model_path),
                settings=sha256(repr((phase_service.VERSION, settings)).encode()).hexdigest(),
                model=prediction_service.identity(s), hand=hand)


def sources(uid,s,hand):
    return dict(pose=stamp(s.pose_output_dir/f"{uid}.json"),
                measurement=stamp(s.measurement_output_dir/f"{uid}.json"),
                phase=stamp(s.phase_output_dir/str(uid)/f"{hand}.json"),
                evaluation=stamp(evaluation_service.location(uid,s,hand)),
                overlay=stamp(s.overlay_output_dir/f"{uid}.mp4"))


def previous(uid,s):
    path = location(uid,s,"result")
    if path.is_file():
        value = Snapshot.model_validate_json(path.read_bytes(),strict=True)
        if value.result.video_id != uid:
            raise ValueError("Wrong video")
        # Refresh presentation from saved evidence without rewriting the snapshot.
        value.result.feedback = feedback_service.build(value.result.evaluation)
        return value


def read(uid,state):
    item = status(uid,state)
    if item.status not in MESSAGES:
        raise HTTPException(409,"Analysis has no current result. Check its status.")
    s, hand = state.settings, item.handedness
    try:
        saved = previous(uid,s)
        if (saved and saved.result.handedness == hand and saved.result.status == item.status
                and saved.inputs == inputs(uid,s,hand) | sources(uid,s,hand)):
            return saved.result
    except (ValueError,OSError):
        raise HTTPException(500,"Invalid saved analysis. Request analysis again.") from None
    raise HTTPException(409,"Analysis inputs changed. Request analysis again.")


def generate(uid,hand,state,stage,times):
    s = state.settings
    stage("validation")
    video = video_service.get_metadata(uid,s)
    identity = inputs(uid,s,hand)
    try:
        cached = previous(uid,s)
    except (ValueError,OSError):
        cached = None
    files = sources(uid,s,hand)
    if (cached and cached.inputs == (identity | files) and "overlay_unavailable" not in cached.result.warnings
            and cached.result.classification.status != "model_unavailable"):
        return cached.result
    stage("pose")
    reuse = cached and all(cached.inputs[k] == identity[k] for k in ("video","detector","settings"))
    if not reuse or files["pose"] == "missing" or files["pose"] != cached.inputs["pose"]:
        pose_service.analyze_pose(uid,s,1)
        reuse = False
    pose, raw = pose_service.load_pose(uid,s)
    signature = pose_service.pose_signature(raw)
    del raw
    warnings = []
    stage("overlay")
    overlay = None
    if pose.frames_with_pose:
        try:
            if reuse and files["overlay"] == cached.inputs["overlay"] != "missing":
                overlay_service.overlay_file(uid,s)
            else:
                with state.overlay_lock:
                    if uid in state.overlay_jobs or len(state.overlay_jobs) >= s.max_concurrent_overlay_jobs:
                        raise HTTPException(429,"Overlay busy.")
                    state.overlay_jobs.add(uid)
                try:
                    overlay_service.generate_overlay(uid,s)
                finally:
                    with state.overlay_lock:
                        state.overlay_jobs.remove(uid)
            overlay = f"/api/v1/videos/{uid}/overlay"
        except Exception:
            warnings.append("overlay_unavailable")
    else:
        warnings.append("no_player_detected")
    stage("measurements")
    measurement_service.generate_measurements(uid,s)
    stage("phases")
    phases = phase_service.generate_phases(uid,s,hand)
    stage("evaluation")
    ev = evaluation_service.generate(uid,s,hand)
    stage("classification")
    record = measurement_service.read_measurements(uid,s)
    prediction = prediction_service.predict(s,pose,record,ev.status)
    stage("feedback")
    feedback = feedback_service.build(ev)
    if pose.detection_rate < .6:
        warnings.append("low_pose_coverage")
    outcome = "completed"
    if ev.status != "completed" or warnings:
        outcome = "partial"
    if not ev.evaluated_rules or not pose.frames_with_pose:
        outcome = "insufficient_data"
        warnings.append(ev.status)
    result = Results(video_id=uid, handedness=hand, status=outcome,
        video=Playback(**VideoMetadata.model_validate(video,from_attributes=True).model_dump(),
                       original_url=f"/api/v1/videos/{uid}/original",overlay_url=overlay),
        pose=Coverage(analysed_frames=pose.frames_processed,detected_frames=pose.frames_with_pose,
                      coverage=pose.detection_rate),
        phases=phases.phases,contact_window=phases.contact_window,keyframes=phases.keyframes,
        measurements=record.summary,evaluation=ev,classification=prediction,feedback=feedback,
        scoring=Similarity(),warnings=list(dict.fromkeys(warnings+ev.warnings)),limitations=ev.limitations,
        created_at=datetime.now(timezone.utc),stage_seconds=times)
    stage("saving")
    result.stage_seconds = times.copy()
    current = sources(uid,s,hand)
    if (inputs(uid,s,hand) != identity or signature != ev.source_pose
            or evaluation_service.read(uid,s,hand) != ev):
        raise HTTPException(409,"Inputs changed during analysis.")
    save(location(uid,s,"result"),Snapshot(inputs=identity | current,result=result))
    return result


def run(uid, hand, state):
    def publish(progress):
        with state.analysis_lock:
            save(location(uid,state.settings,"status"),progress)

    current, started, times = "queued", perf_counter(), {}

    def stage(name):
        nonlocal current, started
        now = perf_counter()
        times[current] = round(now-started,4)
        current, started = name, now
        percent,message = STAGES.get(name,(99,"Saving results."))
        publish(Progress(video_id=uid,handedness=hand,status="processing",progress=percent,
                           current_stage=name,message=message))
    try:
        with state.pose_slots:
            result = generate(uid,hand,state,stage,times)
        publish(Progress(video_id=uid,handedness=hand,status=result.status,progress=100,
                           current_stage="finished",message=MESSAGES[result.status]))
    except Exception as exc:
        message = "Analysis stopped. Please retry or upload a clear MP4."
        if isinstance(exc,HTTPException) and exc.status_code in (400,404,409,503):
            message = exc.detail
        try:
            publish(Progress(video_id=uid,handedness=hand,status="failed",progress=STAGES.get(current,(99,))[0],
                             current_stage=current,message=message))
        except (OSError, HTTPException):
            # Polling recovers an orphaned queued/processing record after storage returns.
            return
    finally:
        with state.analysis_lock:
            state.analysis_jobs.discard(uid)
