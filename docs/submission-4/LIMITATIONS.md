# CourtLab scope and limitations

Team 141 | SparkX 2026 | Submission 4

## Current implementation

The FastAPI backend includes API information, health checks, configurable CORS and a multipart upload route at `POST /api/v1/videos/upload`. Startup requires `python-multipart`.

Uploads require a non-empty file with an .mp4 extension (case-insensitive), the video/mp4 media type and an ftyp marker at byte offset four. OpenCV must open the file, decode its first frame and report valid dimensions, frame count and FPS. Codec support depends on the installed OpenCV build. Later frames may still be corrupt. GET `/api/v1/videos/{video_id}/metadata` repeats these checks on the stored file.

The duration limit defaults to 30 seconds (`MAX_VIDEO_DURATION_SECONDS`). CourtLab compares the unrounded estimate (frame count divided by FPS) with the limit and accepts equality. The internal frame iterator yields zero-based frame indices, estimated milliseconds (index times 1000 divided by FPS) and BGR arrays. Both duration and timestamps can be inaccurate for variable-frame-rate recordings. A failed frame read ends iteration, so reaching the end of the iterator does not prove complete video integrity.

The default limit is 50 MB (50 x 1024 x 1024 bytes). Set `MAX_VIDEO_SIZE_MB` to change it. The limit applies while copying the parsed upload. The multipart parser can spool data before this check, so public deployment also needs a request size limit.

Videos remain on local disk as UUID-named MP4 files in `backend/uploads/`. Relative `UPLOAD_DIR` values resolve from `backend/`. Keep custom storage outside publicly served folders and Git tracking. This storage is temporary in purpose, but successful uploads have no automatic expiry. Define retention and implement cleanup before public deployment.

## Pose detection and model setup

From the repository root on Windows, run the following command after installing backend requirements.

```powershell
.\backend\.venv\Scripts\python.exe backend\scripts\download_pose_model.py
```

The script checks the local model first. If required, it downloads Google's pretrained Pose Landmarker Lite float16 v1, loads the temporary file with MediaPipe and replaces the target only after validation. No API key is needed. The default path is `backend/models/pose_landmarker_lite.task`. Set `POSE_MODEL_PATH` to override it. Relative paths resolve from backend. An existing loadable model is reused, so use a dedicated path for Lite. Tests exercising real inference require the local file and never download it. The API can start without the file. Analysis returns 503 when the model is unavailable.

After upload, call `POST /api/v1/videos/{video_id}/pose`. By default CourtLab rounds source FPS divided by `POSE_TARGET_FPS` (default 10) to the nearest integer step, with a minimum of one. This samples every third frame at 30 FPS and every sixth at 60 FPS. Pass `?frame_step=1` for all frames or another positive step to override sampling. Sampling starts at index zero. Original indices are retained. Estimated timestamps are rounded to integer milliseconds and advanced by at least one millisecond per sample.

The response includes sampling mode, step, effective FPS, counts and the first detection. Detection rate is the fraction of processed frames with a pose. It provides no measure of technique or landmark accuracy. A video with no detections returns no_pose_detected and a null first pose. Each session tracks at most one person. Player identity, landmark accuracy and performance under different recording conditions have not been independently validated. CourtLab uses pretrained weights and has not trained a custom model.

Each successful analysis atomically replaces `backend/outputs/poses/<video_id>.json` (override with `POSE_OUTPUT_DIR`). Schema version 1 stores source metadata, sampling, model filename, statistics and frame records. Each detection has 33 named MediaPipe landmarks with normalized x and y, relative z, visibility and optional presence. Undetected frames have empty landmark lists. No images are stored in JSON. Source videos and pose files remain local without automatic expiry. Keep custom directories outside Git and public folders. Define retention and cleanup before deployment.

Use `GET /api/v1/videos/{video_id}/pose/landmarks?offset=0&limit=10` to read saved records without inference. Offset counts sampled records including misses. Limit ranges from 1 to 100. Each page validates the entire stored file in memory. A new analysis can replace results between page requests.

CPU inference runs in a worker thread with a fresh model session per analysis. `MAX_CONCURRENT_POSE_ANALYSES` defaults to one per server worker. Excess requests receive HTTP 429. Separate workers have independent capacity. There is no shared queue or result history.

## Skeleton overlays

After saving pose results, request `GET /api/v1/videos/{video_id}/overlay/frame/{frame_index}` for a JPEG preview. The zero-based index refers to the original video. The `X-Overlay-Source` header reports detected, interpolated or none. Preview requests decode sequentially to the requested index and do not save images.

OpenCV draws 26 anti-aliased body connections and circular joints, excluding the face. Green lines and white centres have dark borders. Sizes scale with the shorter frame dimension. A joint needs finite on-screen x and y and visibility of at least `POSE_MIN_VISIBILITY` (default 0.5). Missing visibility excludes it. Missing presence is allowed, but a reported presence must meet the same threshold. Both endpoints must qualify to draw a line.

Exact stored indices take priority. With `OVERLAY_INTERPOLATION_ENABLED` enabled (default), intermediate frames use linear interpolation by original index between consecutive samples at most 200 ms apart. Each joint must qualify at both ends. Missing detections interrupt interpolation. No extrapolation is performed. The summary counts interpolated frames within frames_with_overlay. Interpolation estimates motion and can miss rapid changes. Occluded arms can disappear or overlap. In the local trial the torso lines crossed during the side-on follow-through at frame 64 and arm segments were missing at frame 85. These visualisations do not establish biomechanical accuracy or identify strokes.

Call `POST /api/v1/videos/{video_id}/overlay` to encode a silent MP4 from the original frames and saved pose JSON. There is no new inference. FFmpeg is resolved by imageio-ffmpeg and requires libx264. The output uses H.264, yuv420p and fast-start metadata. Odd dimensions receive one black pixel of padding on the right or bottom as needed. Nominal FPS is constant, so variable-rate timing may differ. Audio is omitted. Lossy compression and colour conversion may change pixels.

The worker streams one frame at a time and holds the pose data in memory. By default one generation runs per worker (`MAX_CONCURRENT_OVERLAY_JOBS`). Duplicate jobs for a video in the same worker and excess jobs return HTTP 429. Workers do not share locks. Completed videos replace the previous output atomically at `backend/outputs/overlays/<video_id>.mp4`. Keep `OVERLAY_OUTPUT_DIR` separate from uploads and outside Git and public storage. Local outputs have no automatic expiry.

Use `GET /api/v1/videos/{video_id}/overlay` for inline playback with byte ranges or append `?download=true`. A saved pose file fingerprint in the MP4 is checked against the current JSON. Changed content returns HTTP 409 until regenerated. Regenerate manually after changing rendering settings. Playback and seeking were verified in headless Chromium. Other browsers and device codecs have not been verified.

## Planned MVP

CourtLab will analyse recorded videos of one player performing tennis forehands. The plan is to use a pretrained pose estimation model to measure body movement and apply rules to those measurements to generate technique feedback. Other strokes, multi-player analysis and live video are outside the MVP scope.

## Technical limitations

Automated tennis analysis and technique feedback are pending. Systematic evaluation across recording conditions and independent accuracy testing remain pending.

## Sample data

No sample footage is included in this milestone. Record the source, permission to use and intended purpose of any footage added later.

## Simulated integrations

No integrations are simulated in this milestone. Document any future simulations and explain how their behaviour differs from the intended integration.
