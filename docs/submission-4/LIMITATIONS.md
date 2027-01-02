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

## Approximate 2D image-plane measurements

Run `POST /api/v1/videos/{video_id}/measurements` after pose detection. The service reads stored samples without decoding video, interpolating points, reading the overlay or invoking MediaPipe. The original upload must still exist. Only x and y are used. Multiplying x by the original width and y by the original height restores the pixel aspect ratio before computing geometry. Coordinates remain floating point throughout. Left and right follow the anatomical landmark labels regardless of dominant hand.

- Elbow and knee angles are internal angles in degrees at the middle point of shoulder-elbow-wrist and hip-knee-ankle. The implementation takes the inverse cosine of the dot product divided by the product of segment lengths, clipping the ratio to [-1, 1]. Knee flexion is separately reported as 180 degrees minus the internal angle.
- Shoulder and hip tilts use atan2(-dy, dx) in degrees, folded to [-90, 90) so reversing endpoint order preserves orientation. Positive tilt rises toward screen right. These values cannot establish axial rotation.
- Torso inclination uses the vector from the hip midpoint to the shoulder midpoint and atan2(dx, -dy) in degrees. Zero points up and positive angles point toward screen right. Screen direction alone cannot identify forward or backward lean.
- Stance is the Euclidean ankle separation in pixels. Its normalised value divides by the projected midpoint-to-midpoint torso length.
- Each wrist has an x and y position in pixels from the top left, displacement in pixels since the preceding processed sample, and speed in pixels per second. Speed divides displacement by the actual elapsed timestamp interval in seconds. Timestamps are themselves estimates from frame index and nominal FPS. No wrist motion is reported on the first frame, across missing wrists, or for non-positive or excessive intervals. The default maximum is 200 ms (`MEASUREMENT_MAX_WRIST_GAP_MS`).

### Reliability and coverage

These are engineering heuristics. Visibility is required and presence is checked when supplied. Both must meet `MEASUREMENT_MIN_VISIBILITY` (default 0.6). Off-screen, missing and non-finite points invalidate dependent measurements only. Projected limb segments, tilt baselines, torso lengths and stance widths must reach `MEASUREMENT_MIN_SEPARATION_RATIO` times the shorter frame dimension (default 0.025). This rule can remove genuine narrow stances or strongly foreshortened limbs. Missing metrics are null with reasons. Valid zero angles and zero movement remain zero.

Each frame reports an available metric count, landmark issues, metric-specific exclusions and warnings. A proper intersection of the two shoulder-to-hip lines, a shoulder or hip span below 15% of projected torso length, or a torso pointing horizontally or downwards triggers a caution. For acute joints the shorter segment endpoint projecting within the minimum distance of the longer segment also triggers a caution. Rotation and occlusion can create these projections. Cautions alone do not erase otherwise defined 2D values. Inspect flagged frames before interpreting extremes, especially small elbow angles.

Statistics exclude null values and weight each retained sample equally. Tied extrema use the first original frame index. Tilt spans above 90 degrees and inclination spans above 180 degrees cause the numerical aggregates to be withheld because of orientation wrap risk. Coverage counts valid values divided by possible values, with 19 equally weighted scalar fields per processed frame overall. Coverage is neither accuracy nor a technique score. An analysis with no detected pose returns no_pose_detected. If poses exist but no measurements pass the checks, the status is insufficient_data.

### Storage and retrieval

The latest successful result atomically replaces `backend/outputs/measurements/<video_id>.json` (override with `MEASUREMENT_OUTPUT_DIR`). Keep it separate from pose storage and outside Git. Results remain on local disk until removed. GET on the same measurements URL returns saved statistics. Append `/frames?offset=0&limit=10` for pages of up to 100 processed frames or `/frames?frame_index=43` for an original index. An unsampled index returns an empty list. Reads validate the complete measurement JSON and check the source pose fingerprint. Changed pose content returns HTTP 409. Rerun POST after changing measurement settings.

The camera angle, roll, zoom, camera movement, perspective, frame sampling, occlusion and tracking noise can change these values. Wrist speeds include image motion and tracking jitter. There is no physical distance calibration, 3D reconstruction, independent scientific validation, racket speed estimate or ball speed estimate.

## Single-forehand phase estimates

CourtLab assumes the clip contains one intended forehand. The caller supplies the playing hand using the anatomical side assigned in the saved landmarks. The detector cannot distinguish forehands from backhands, serves, non-playing arm movements or other gestures. A fixed side or oblique view with a visible full body and a clear sweep across the image works best for these rules. The swing axis comes from the observed motion, so screen X may increase or decrease. Mirroring can still affect anatomical labels. Check the overlay to confirm the selected wrist. Motion toward the camera, camera motion, perspective changes, occlusion, tracking jumps and cropped views can move or hide boundaries.

### Usage and storage

1. Upload a video, save poses and generate measurements. Full-frame analysis is preferable for short events.
2. Send `POST /api/v1/videos/{video_id}/phases` with `{"handedness":"right"}` or `{"handedness":"left"}`.
3. Read the saved timeline with `GET /api/v1/videos/{video_id}/phases?handedness=right` or just events with `GET /api/v1/videos/{video_id}/phases/keyframes?handedness=right`. Omitting the hand selects the only available result. If both exist, choose explicitly or receive 409.

Schema 1 records the algorithm version, UTC analysis time, original metadata, parameters and both source fingerprints. Files are written atomically to `backend/outputs/phases/{video_id}/{handedness}.json`. Configure the root with `PHASE_OUTPUT_DIR`. A completed run replaces the previous result for that hand, including a valid negative outcome. Reprocessing never changes input files. Changed source bytes return 409. Refresh measurements after a pose change, then regenerate phases. Rerun manually after a configuration or algorithm change. Each worker rejects overlapping analysis of the same video with 429. Workers have independent locks. Files remain local without automatic expiry.

### Movement and candidate rules

The detector joins original indices and times in the measurement and pose records. It uses wrist pixels relative to the average of both shoulders and hips in aspect-corrected image coordinates. The median usable shoulder-midpoint to hip-midpoint distance supplies one fixed scale per analysis. This reduces whole-body translation and avoids spurious motion from a changing denominator. Saved measurement visibility and presence requirements apply. Each observation uses the weakest available landmark reliability, multiplied by 0.9 for a narrow torso projection and 0.75 for crossed torso segments.

| Setting | Default | Purpose |
|---|---:|---|
| PHASE_SMOOTHING_MS | 65 | Radius of triangular temporal smoothing. Close samples have more influence on the local mean. |
| PHASE_MAX_GAP_MS | 150 | Maximum elapsed interval between reliable endpoints for linear interpolation and continuity. |
| PHASE_MIN_SPEED | 1.8 | Minimum burst speed in projected torso lengths per second. |
| PHASE_MIN_AMPLITUDE | 0.65 | Minimum displacement in torso lengths across a local burst. |
| PHASE_MIN_SUSTAIN_MS | 75 | Minimum elapsed high-speed support to reject single-sample noise. |
| PHASE_STABLE_MS | 120 | Minimum quiet period for preparation or recovery. |
| PHASE_COMPETITION_RATIO | 0.78 | Runner-up rank divided by best rank at which selection becomes ambiguous. |

A single excursion exceeding half the amplitude floor on both sides that immediately returns within half the shorter excursion is treated as a spike. Short gaps receive at most half the weaker endpoint reliability. Long gaps split the series. The detector never extrapolates. Smoothing and centered position differences use actual sample milliseconds. Selected key frames use observed samples. Nominal source times may still be approximate. Sparse sampling can miss short bursts.

A candidate needs five observed samples in its continuous run. Local speed maxima must reach the greater of the speed floor and 1.8 times the observed twentieth percentile. A chord spanning up to 200 ms on each side defines direction. Both sides must contribute at least 15% of the amplitude floor and net displacement must reach 65% of path length. Speed must remain above the greater of half the adaptive threshold and 35% of peak for the configured support interval. Relative prominence above the higher of the two flank minima must reach 0.18.

Rank combines the geometric mean of chord amplitude and peak speed, path consistency, a prominence factor from 0.6 to 1, and up to four 4% movement bonuses added to the support factor. Supporting changes use the playing elbow (15 degrees), either knee or torso inclination (6 degrees), normalised stance (0.12 torso lengths) and playing-shoulder-to-wrist distance (0.2 torso lengths). Neighbouring maxima within 400 ms are consolidated. These are engineering defaults intended to reject jitter and distinguish competing bursts. They have not been fitted to labelled strokes.

### Timeline and reliability

Preparation requires stable movement before the take-back. Stability requires speed at most 45% of the configured speed floor. Backswing moves against the learned axis by at least 40% of the amplitude floor, then reverses at maximum take-back. The forward sweep runs from that reversal or supported acceleration to the estimated event. Continued travel of at least a quarter of the amplitude floor with slowing supports follow-through. Its end marks the projected excursion and can precede completion of the arm wrap. Recovery needs a return toward the starting side and a stable interval. A clipped movement may have a visible interval but no supported onset or end key frame.

Intervals share transition instants. Their durations are end time minus start time. Unclassified samples have zero reliability. The estimated contact window is separate from these intervals. Its event is the observed sample nearest the speed and elapsed-time weighted centre of the contiguous region above 60% of the relative peak. The window adds one adjacent sample on each side within the run. It is a timing heuristic, not a statistical confidence interval. The separate peak wrist key uses the greatest valid saved pixel speed during the selected excursion. No racket or ball is tracked.

Reliability ranges from 0 to 1 and expresses heuristic evidence strength. The base averages seven terms including mean signal and measurement coverage, observed fraction in the burst, local landmark quality, amplitude capped at twice the minimum, prominence, directional consistency and supporting change count capped at three. Competition reduces this by up to 35% in proportion to the runner-up ratio. Phase reliability multiplies the base by mean local quality. Key frames use individual quality. Contact receives a further 0.75 multiplier. An abrupt saved speed peak above twice its local neighbour median reduces the peak multiplier to 0.75, contact to 0.6 and overall reliability by 10%. Overall reliability also multiplies by 0.65 plus 0.35 times the fraction of five supported motion intervals. This is neither calibrated probability nor technique accuracy.

HTTP 200 includes detected (all five intervals), partial (some supported), ambiguous (competing candidates), no_swing_detected (no qualifying burst) and insufficient_data (inadequate or interrupted evidence). No selected swing yields no event estimates. Validation requires independently labelled clips across players, hands, views, frame rates and missing-data conditions. Compare event timing and boundary errors against human annotations before relying on estimates.

### Partial swing diagnostics

Local runs used every frame, the selected hand and the same MediaPipe model with optional classification disabled. All three overlays rendered. The before and after columns show analysis status, evaluated rules out of 20 and recommended drills. Both diagnostics originally had only an unclassified interval because two weaker candidates competed after the main sweep was rejected.

| Recording | Pose detections | Reliable wrist and torso / measurement coverage | Before | After | Supported phases after |
| --- | --- | --- | --- | --- | --- |
| Sample, right, 720×1280 | 86/86 | 89.5% / 85.6% | partial, 17, 2 | partial, 17, 2 | Backswing, forward swing, follow-through (unchanged) |
| Front view, left, 640×480 | 73/73 | 83.6% / 94.8% | insufficient_data, 0, 0 | partial, 12, 0 | Forward swing in progress, follow-through, recovery |
| Portrait, right, 478×850 | 243/243 | 84.8% / 80.6% | insufficient_data, 0, 0 | partial, 18, 3 | Preparation, backswing, forward swing, follow-through |

In table order, timestamp increments were 33–34, 55–56 and 16–17 ms. Median torso lengths were 211.6, 111.3 and 137.4 pixels. Selected wrist chords spanned 1.94, 1.68 and 1.50 torso lengths with peaks of 9.48, 5.91 and 10.97 torso lengths per second. The existing pixel conversion and torso scaling handled these aspect ratios.

Two exceptions to the standard candidate checks apply in forehand-2d-v2. Both require twice the adaptive speed threshold, twice the displacement floor and at least two supporting changes.

- **Interrupted onset.** Left wrist visibility fell below 0.6 for 12 frames. Tracking resumed at 1889 ms during the sweep. Two-sided prominence at 2056 ms was 0.12, below 0.18. The remaining candidates at 389 and 3889 ms had a rank ratio of 0.93, above the ambiguity limit of 0.78. A burst underway when tracking resumes can now use visible deceleration if speed falls to half the peak or lower, consistency reaches 0.85, support lasts twice the minimum duration and the chord is fully observed. No onset keyframe is inferred across the gap. Drills requiring the truncated forward swing are withheld.
- **Curved finish.** The portrait sweep at 1749 ms had a displacement-to-path ratio of 0.632, below 0.65. Preparation and later movement at 1116 and 3215 ms competed at a ratio of 0.89. A strong curved path can now retry direction over 150 ms on each side while keeping the original 200 ms flanks for prominence. Consistency reached 0.784. The same ambiguity check still applies.

The review separates rule evaluation from descriptive observations and stricter drill eligibility. Remaining exclusions were as follows.

- **Sample, 14 observations.** LB01 and LB02 lacked preparation. LB04 and LB05 had time gaps. SW04 had noisy speed and SW05 had variable timing evidence with reliability 0.33. Recovery was unseen.
- **Front view, 8 observations.** LB01–03, UB01 and SW01 lacked required phases. SW04 lacked temporal resolution, SW06 had only two samples over too short an interval and SW08 lacked continuity evidence. LB05 and UB05 varied excessively. UB03 and SW05 had missing or weak evidence and reliability 0.38. The forward interval had four wrist samples and three usable elbow samples, below the six required for a drill. Its reliability was 0.49 against a 0.70 coaching minimum.
- **Portrait, 13 observations.** LB02, LB03, LB05 and LB06 varied excessively. SW04 had noisy speed, SW05 had reliability 0.33 around an abrupt peak and SW06 lacked sufficient duration. Tracking broke after the finish, so later walking did not establish recovery.

These three examples cannot establish general accuracy. A projected wrist sweep cannot identify a sport, confirm ball contact or automatically determine handedness. Reanalyse old sessions to apply the new phase version. Reference profiles require matching algorithm versions.

## Phase-specific technique evaluation

[The evaluation engine](TECHNIQUE_EVALUATION.md) describes projected motion in saved phases. The 20 rules use provisional engineering gates. Reliability expresses support for an observation. No clinical, coaching or performance threshold has been validated. Missing preparation and recovery cannot establish a player fault. Contact and peak timing share wrist data, while projected follow-through can end before the arm finishes moving.

The authorised right-handed example returned 17 neutral observations, two missing-phase results and one withheld acceleration estimate. Fingerprints cover the saved analysis chain. The MP4 is checked by UUID and presence only. Concurrent generation protection is local to one app process. Diagnostics are local verification artifacts.

## Reference Similarity Score

[Commit 10](TECHNIQUE_SCORING.md) compares saved projected measurements only when an explicit compatible reference exists. No real profiles are installed. Without a selection the API returns reference_required and null overall similarity. The isolated synthetic example has no coaching or performance meaning.

Recording conditions are declared by the caller. The legacy measurement schema has no independent algorithm version. Category weights, dispersion assumptions, reliability gates and coverage limits await coach review and independent testing. The catalog is read-only and assumes trusted local files. Concurrency protection is process-local.

## Offline THETIS pilot

[Dataset preparation](DATASET.md) is implemented for local research. The forehand-only MVP has no automatic stroke classification. The frozen set now has 327 usable forehands. Each holdout contains only nine players. [Offline classification](MODEL_TRAINING.md) targets participant expertise independently of scoring. The local linear SVC is fitted. Independent external validation remains pending. Repeated clips are statistically dependent and uncalibrated outputs cannot grade technique. Duration, FPS, landmark coverage and tracking artefacts may confound results. Mirroring and occlusion can mislead the experimental hand heuristic. No reviewed hand, view, framing or metric resolution evidence is available for real profiles. The research-use statement does not establish redistribution, publication, cloud transfer or commercial model rights. Group expertise does not certify a stroke. Simulated strokes without ball contact and variable viewpoints restrict comparisons. Identical bytes are detected, while re-encoded near duplicates require separate review.

## Planned MVP

CourtLab will analyse recorded videos of one player performing tennis forehands. The plan is to use a pretrained pose estimation model to measure body movement and apply rules to those measurements to generate technique feedback. Other strokes, multi-player analysis and live video are outside the MVP scope.

## Technical limitations

Automatic stroke classification is outside the MVP. Personalised observations and optional practice ideas are descriptive. Similarity scores require compatible reference evidence. Systematic evaluation across recording conditions and independent accuracy testing remain pending.

## Sample data

Submission 4 includes a [sample forehand for testing](../../seed/README.md). Record the source, permission to use and intended purpose of any footage shared.

## Simulated integrations

No integrations are simulated in this milestone. Document any future simulations and explain how their behaviour differs from the intended integration.

## Automated MVP workflow

The [backend](BACKEND.md) supports a single local worker and one intended forehand per recording. Interrupted jobs require retry. Camera angle, occlusion, framing and estimated phases affect descriptive outputs. The seven optional practice activities are general observation exercises. No diagnosis or validated technique correction is provided. The classifier has limited generalisation and remains disabled by default. Reference similarity needs a compatible real profile. Original MP4 playback depends on browser codec support.

## Personalised coaching

Experimental coaching has not been independently validated by a professional tennis coach. Full pose coverage can coexist with hidden joints or incomplete phases. Camera depth can mimic a pause. Review before changing technique. See [coaching rules](COACHING_RULES.md).

## Production demo

Both [local Docker tests](DEPLOYMENT.md#constrained-docker-results) completed three analyses of the same 2.867-second clip. The second test reached the full 512 MiB limit with zero out-of-memory kills. No memory headroom remained at that peak. Longer and higher-resolution recordings remain unverified. The team deployed and manually tested v1.0.0 and v1.0.1 on Render. Hosted capacity remains unmeasured.

Recordings, overlays and results are temporary. The default retention period is one hour. Cleanup waits for idle API periods and can be delayed. Render can discard files earlier on restart, redeployment or spin-down. Browser history may still list expired reviews. Keep the original recording for reupload.

A UUID link grants access to recordings and results. Use only consented demo recordings. Fixed request lengths and single-job admission do not bound decoded video memory or prevent storage abuse. Resolve model redistribution permissions before hosting.
