# CourtLab | Phase-specific technique evaluation

Commit 09 describes a single intended forehand from saved observations. Each finding links a rule version, input measurements, original frame indices and millisecond timestamps, coverage, evidence reliability and warning codes. There is no technique score or automatic coaching.

## Evidence and scope

The following studies guide the choice of variables. The formulas and evidence gates below are CourtLab engineering decisions. No experimentally validated quality threshold is available here.

- R1. [Reid, Elliott and Crespo (2013), Mechanics and Learning Practices Associated with the Tennis Forehand: A Review](https://www.jssm.org/jssm-12-225.xml-Fulltext). The review describes variation in arm mechanics with grip and discusses elbow and wrist motion. It identified limited follow-through research at the time. We describe both bent and straight arm patterns.
- R2. [Nesbit, Serrano and Elzinga (2008), The Role of Knee Positioning and Range-of-Motion on the Closed-Stance Forehand Tennis Swing](https://pubmed.ncbi.nlm.nih.gov/24150143/). The abstract reports a closed-stance study of 16 female college players. Both increased and restricted knee motion affected racket velocities. That cohort cannot establish an ideal flexion for every player.
- R3. [Landlinger et al. (2010), Key Factors and Timing Patterns in the Tennis Forehand of Different Skill Levels](https://www.jssm.org/jssm-09-643.xml-Fulltext). The 3D study distinguishes segment and racket velocities and compares timing between groups. This motivates separating peak definitions and avoiding any inference of impact from wrist motion alone.
- R4. [Wade et al. (2023), Examination of 2D frontal and sagittal markerless motion capture](https://doi.org/10.1371/journal.pone.0293917). Occluded-side hip and knee measurements in walking showed greater error variability. This informs caution about projection and occlusion. The study did not validate tennis analysis.

Grip, anatomy, style, skill, ball height, intended shot, spin and viewpoint all affect interpretation. A change in projected angle or speed cannot establish force, physical braking, rotation, racket velocity, medical risk or technical quality.

## Data flow

The API calls evaluation_service with a UUID and optional hand. A stored MP4 must exist. The service loads saved pose metadata and landmarks, the measurement record and the chosen phase result. It checks schema versions, pose signature, measurement SHA-256, phase algorithm, hand, video ID, dimensions, sampling, frame order, timestamps, interval endpoints and key references. The measurement format exposes a schema version and reliability settings rather than a separate algorithm identifier. There is no video decode, inference, measurement regeneration or phase detection.

In app/computer_vision/technique_evaluation, features aligns samples and reuses phase_signals.prepare with the saved settings. The three body and swing modules supply calculations to reliability.assess. The evaluator collects findings in registry order. These modules have no filesystem or HTTP operations.

The service stores schema 1, projected-motion-v1 and registry 1.0 under EVALUATION_OUTPUT_DIR (default backend/outputs/evaluations)/{video_id}/{hand}.json. A process-local lock prevents overlapping writes per video. A same-directory temporary file is closed and the pose, measurement and phase fingerprints rechecked before atomic replacement. Failed writes preserve the previous result. Reads check identities, policy SHA-256, versions and result consistency. The MP4 is identified by UUID and presence, so replacement in place under the same UUID is outside the saved fingerprint chain. Multiple server processes would need shared locking.

## Features and timing

- Use original sampled frames in inclusive intervals. Contact has its own overlapping window. Shared endpoints count once in pooled statistics. Unclassified frames remain outside the rules.
- Filter missing values, saved unavailability and unreliable visibility or presence. For scalar angles and width, reject an isolated reversal if both jumps exceed the largest of six local median absolute deviations, three times the neighbour difference, the absolute neighbour mean and a numerical floor. Avoid signed wrap across tilt ranges above 90 degrees or inclination ranges above 180 degrees.
- Report minimum, maximum, mean, median, p10, p90, range, sample count, coverage, landmark reliability and observed duration. Start and end are medians of the first and last thirds of valid elapsed time. Change = end minus start. Trend per second = 1000 times change divided by the difference of the two median timestamps in ms. A zero denominator yields null. Medians weight samples equally.
- Flexion = 180 degrees minus internal knee angle. Paired flexion = (left + right) / 2. Stance = pixel ankle distance / shoulder-to-hip midpoint distance. Ankle position = (ankle minus hip midpoint) / current torso length. These ratios reduce translation and scale effects but remain sensitive to foreshortening.
- Wrist position = (wrist minus midpoint of shoulder and hip centres) / median valid torso length, in aspect-correct pixels. Reuse the detector's short-gap bridge and triangular smoothing (defaults 150 ms maximum gap and 65 ms radius). Bridged samples cannot directly support findings. They can influence neighbours. Speed = Euclidean displacement between adjacent surrounding smoothed samples / elapsed seconds, one-sided at run ends. Path length sums successive distances. Displacement uses coordinate-wise endpoint medians. Progression = raw endpoint distance / path length, zero for a stationary path.
- SW03 reports a peak if its excess over the median exceeds 20% of the larger of median speed and the phase speed floor. Isolated extremes are flagged. SW04 uses the median of secant slopes spanning at least 40% of the interval, sampling up to 60 points. Require at least seven samples over 150 ms with gaps at most 60 ms. Reject abrupt or variable signals, total speed variation above three ranges, quartiles straddling zero or an interquartile spread above max(1, twice the absolute slope).
- SW05 compares the saved pixel-speed peak to the proxy time. Both use wrist signals. SW06 starts at the window end and stops at the saved projected end. SW07 uses follow-through samples from the peak onward. SW08 requires six continuous samples and measures the longest interior run at or below 20% of p90 speed, flanked by two moving samples on both sides. The saved stability duration (default 120 ms) distinguishes sustained runs. Tracking loss cannot establish hesitation.

## Evidence gates

The following settings use the EVALUATION_ prefix. These defaults screen sparse or noisy evidence. They are provisional and have no player-quality meaning.

| Setting | Default | Purpose |
|---|---:|---|
| MIN_COVERAGE | 0.60 | Require a majority of eligible samples per interval |
| MIN_FRAMES | 3 | Avoid single-point and two-point descriptions |
| MIN_DURATION_MS | 80 | Avoid very short observations at high FPS |
| MIN_PHASE_RELIABILITY | 0.35 | Block weak required boundaries and events |
| MAX_INTERPOLATION | 0.20 | Limit dependence on bridged wrist samples |
| ANGLE_TOLERANCE | 3 degrees | Describe small angular changes as limited |

Measurement support is the 25th percentile of per-frame minimum landmark confidence (visibility and available presence). Coverage is valid divided by requested sample count. Reliability = min(required interval and key reliability, measurement support, pooled coverage, smallest group count / 6, 1) times (1 minus interpolation fraction) times applicable penalties. Projection caution multiplies by 0.90, raw range above 2.5 times p90-p10 by 0.85, and each of a time gap, abrupt speed peak or truncated follow-through by 0.80. Required continuity blocks interior gaps. Zero marks unavailable evidence. Bins are low below 0.4, moderate from 0.4 to below 0.7 and high from 0.7. These describe support only. They have no probability or accuracy interpretation.

Missing intervals yield not_applicable. Failed gates yield insufficient_data with reason codes. Usable results are neutral_observation. The schema reserves positive_observation and potential_issue for future defensible criteria. Overall completed requires a detected stroke and all rules supported. Partial coverage yields partial, no usable observations yields insufficient_data. Ambiguous, no_swing_detected and insufficient_data inputs produce no findings with values.

## HTTP API

Prefix video routes with /api/v1/videos/{video_id}. In Swagger at /docs, send POST /evaluation with `{"handedness":"right"}` or left. Omit the body for a single saved phase analysis. GET routes accept ?handedness=right or left to select a saved evaluation.

| Method and path | Response |
|---|---|
| POST /evaluation | Generate and persist the complete result |
| GET /evaluation | Return the current result with phase statistics and findings |
| GET /evaluation/summary | Return counts, reliability bins and warnings |
| GET /evaluation/phases/{phase} | Filter by interval including shared rules, e.g. estimated_contact |
| GET /api/v1/evaluation/rules (absolute) | Return rules, references and current policy |

Valid partial or insufficient evidence returns 200. Missing files return 404, stale sources, hand conflicts or concurrent jobs 409, invalid requests 422 and corrupt data or storage failures 500.

## Catalogue

Version 1.0 for every rule. Movement means all available segmented movement intervals including preparation and recovery when present. These pooled rules conservatively require each included interval to meet the gates. A separate contact window never adds duplicate samples. The registry exposes categories, units, versions and minimum inputs.

| Rule | Intervals | Inputs | Interpretation | Limits | Evidence |
|---|---|---|---|---|---|
| LB01 Preparation knee flexion | preparation | left_knee_flexion, right_knee_flexion | Median bilateral mean and side ranges | Pose depends on ball height. | descriptive_measurement, R2 |
| LB02 Take-back loading movement | preparation, backswing | left_knee_flexion, right_knee_flexion | Backswing minus preparation median flexion | Flexion does not measure load. | descriptive_measurement, R2 |
| LB03 Lower-body extension | backswing, forward_swing | left_knee_flexion, right_knee_flexion | Forward minus backswing median flexion | No ground force estimate. | descriptive_measurement, R2 |
| LB04 Stance width | movement | stance_width_normalised | Median and change by phase | No preferred stance width. | descriptive_measurement, R1, R4 |
| LB05 Projected foot movement | movement | stance_width_normalised, ankles, hips | Largest robust phase excursion of either hip-relative ankle | Camera movement and deliberate footwork can change this. | descriptive_measurement, R1, R4 |
| LB06 Knee difference | movement | left_knee_flexion, right_knee_flexion | Median paired left minus right flexion | Differences can be intentional. | descriptive_measurement, R2, R4 |
| UB01 Backswing elbow | backswing | playing_elbow_angle | Median, range and available reversal angle | Grip and anatomy vary. | descriptive_measurement, R1 |
| UB02 Forward elbow movement | forward_swing | playing_elbow_angle | Late minus early median internal angle | Both straight and bent arms occur. | descriptive_measurement, R1 |
| UB03 Contact-window elbow | estimated_contact | playing_elbow_angle | Median and range over the event window | Impact time is unknown. | descriptive_measurement, R1, R3 |
| UB04 Torso inclination | movement | torso_inclination | Signed phase medians and changes | Screen inclination is not trunk rotation. | descriptive_measurement, R3, R4 |
| UB05 Shoulder tilt | movement | shoulder_tilt | Signed phase medians and changes | No axial rotation estimate. | descriptive_measurement, R3, R4 |
| UB06 Hip tilt | movement | hip_tilt | Signed phase medians and changes | No kinetic-chain efficiency inference. | descriptive_measurement, R3, R4 |
| SW01 Take-back wrist displacement | backswing | relative_wrist | Distance between robust endpoint positions | Projected displacement only. | descriptive_measurement, R1, R3 |
| SW02 Forward progression | forward_swing | relative_wrist | Net displacement and net-to-path ratio | Direction is camera dependent. | descriptive_measurement, R1, R3 |
| SW03 Wrist speed development | forward_swing | relative_speed | End minus start speed with peak timing and prominence | Not racket speed. | descriptive_measurement, R3 |
| SW04 Projected acceleration | forward_swing | relative_speed | Median of elapsed-time secants | Noise can dominate derivatives. | engineering_heuristic, R1, R4 |
| SW05 Peak timing | forward_swing, estimated_contact | playing_wrist_speed_px_s, peak_wrist_speed | Saved peak time minus contact proxy time | The two estimates share wrist signals. | engineering_heuristic, R3 |
| SW06 Post-window continuation | follow_through, estimated_contact | relative_wrist | Displacement from the window end through the observed follow-through | Arm wrap can continue beyond the projection. | descriptive_measurement, R1 |
| SW07 Speed after peak | follow_through | relative_speed, peak_wrist_speed | Late speed minus early speed after the peak | Physical deceleration is unconfirmed. | descriptive_measurement, R1, R3 |
| SW08 Swing continuity | forward_swing | relative_speed | Longest interior low-speed interval between sustained movements | Low projected speed cannot establish hesitation. | engineering_heuristic, R1, R4 |

## Right-handed verification

| ID | Phase | Metric | Value | Unit | Status | Reliability | Observation |
|---|---|---|---:|---|---|---:|---|
| LB01 | preparation | paired_flexion | n/a | degrees | not_applicable | 0.0000 | No observation. Required phase missing. |
| LB02 | preparation, backswing | loading_change | n/a | degrees | not_applicable | 0.0000 | No observation. Required phase missing. |
| LB03 | backswing, forward_swing | flexion_change | 4.5943 | degrees | neutral_observation | 0.6833 | Median paired knee flexion increased. |
| LB04 | backswing, forward_swing, follow_through | stance_median | 0.9312 | torso lengths | neutral_observation | 0.5696 | Projected ankle spacing relative to visible torso length. |
| LB05 | backswing, forward_swing, follow_through | ankle_excursion | 0.5877 | torso lengths | neutral_observation | 0.5696 | Largest hip-relative ankle shift. Intentional footwork is possible. |
| LB06 | backswing, forward_swing, follow_through | left_minus_right | 16.3808 | degrees | neutral_observation | 0.7120 | Left minus right knee flexion. Unequal loading may be intentional. |
| UB01 | backswing | elbow_median | 104.5651 | degrees | neutral_observation | 0.7167 | Median playing elbow angle during take-back. |
| UB02 | forward_swing | elbow_change | -18.0966 | degrees | neutral_observation | 0.7986 | The projected playing elbow flexed during the forward swing. |
| UB03 | estimated_contact | window_elbow | 140.5795 | degrees | neutral_observation | 0.4798 | Median elbow angle across the estimated contact window. |
| UB04 | backswing, forward_swing, follow_through | inclination_median | 1.4039 | degrees | neutral_observation | 0.7120 | Median projected torso inclination. |
| UB05 | backswing, forward_swing, follow_through | shoulder_median | 0.8007 | degrees | neutral_observation | 0.7120 | Median projected shoulder tilt. |
| UB06 | backswing, forward_swing, follow_through | hip_median | -2.2333 | degrees | neutral_observation | 0.7120 | Median projected hip tilt. |
| SW01 | backswing | net_displacement | 1.2961 | torso lengths | neutral_observation | 0.7215 | Wrist displacement relative to the torso during take-back. |
| SW02 | forward_swing | forward_displacement | 0.8381 | torso lengths | neutral_observation | 0.7986 | Forward wrist displacement relative to the torso. |
| SW03 | forward_swing | speed_change | 5.9043 | torso lengths/s | neutral_observation | 0.6389 | Projected speed increased across the sampled interval. |
| SW04 | forward_swing | speed_slope | n/a | torso lengths/s^2 | insufficient_data | 0.0000 | Insufficient evidence. noisy speed signal. |
| SW05 | forward_swing, estimated_contact | peak_offset | 0.0000 | ms | neutral_observation | 0.3262 | Peak speed fell within the proxy window. Both use wrist motion. |
| SW06 | follow_through, estimated_contact | continuation | 0.3907 | torso lengths | neutral_observation | 0.4318 | Projected continuation after the window. The arm may keep wrapping. |
| SW07 | follow_through | post_peak_change | -4.4870 | torso lengths/s | neutral_observation | 0.4318 | Projected speed decreased across the sampled interval. |
| SW08 | forward_swing | low_speed_duration | 0.0000 | ms | neutral_observation | 0.7986 | No sustained interior low-speed interval was resolved. |

Authorised video 2a07999b-ef47-4c2f-bc3f-f8537d98b041 used the existing right-hand analysis. Live Uvicorn returned HTTP 200 for Swagger, OpenAPI and all five evaluation operations. GET matched POST. The estimated_contact route returned UB03, SW05 and SW06.

Actual summary excerpt

```json
{"status":"partial","registered_rules":20,"evaluated_rules":17,"unavailable_rules":3,
 "counts":{"neutral_observation":17,"positive_observation":0,"potential_issue":0,"insufficient_data":1,"not_applicable":2},
 "reliability_distribution":{"low":1,"moderate":7,"high":9}}
```

The backswing spans frames 1-34, forward swing 34-45 and projected follow-through 45-53. Neither preparation nor recovery was segmented. The estimated contact window covers frames 42-48. The relative speed maximum was 9.4845 torso lengths/s at frame 44 (1467 ms). The saved peak was 3337.56 pixels/s at frame 45 (1500 ms), coincident with the proxy. The abrupt peak warning blocked acceleration. SW06 used frames 48-53 over 167 ms. Movement beyond frame 53 remains visible in contextual signals without extending the saved interval.

Local files under backend/outputs/evaluations/{video_id}/diagnostics are knees.png, elbow.png, speed.png, stance.png, torso.png, timeline.png, overview.png and summary.json. The inspected overview shows gaps in early ankle spacing and later elbow and speed measurements. Crosses mark unavailable values. Amber marks the proxy window. Outputs stay outside Git.

## Verification and future validation

Historical milestone results (see [current verification](../../README.md#verification)). The backend suite passed 316 tests including all 266 prior tests. Synthetic data exercises irregular time, mirrored and sampled motion, incomplete intervals, unreliable landmarks, abrupt changes, concurrent requests and persistence failures. One clip is a regression example only.

Collect consented multi-view recordings across hands, grips, stances, spin, ball heights, occlusions and frame rates. Have independent raters mark events and uncertainty, compare projected signals with synchronized reference measurements, and quantify timing errors, repeatability and abstention rates by condition. Select engineering settings on development participants and report performance on separate players before considering any quality criteria.
