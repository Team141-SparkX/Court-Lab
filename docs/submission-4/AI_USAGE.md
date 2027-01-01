# CourtLab AI usage

Team 141 | SparkX 2026 | Submission 4

The team used ChatGPT and OpenAI Codex to assist with requirements analysis, technology evaluation and architecture planning. The tools also helped prepare the project structure, configure Git ignore rules and check the local development environment.

AI assistance included generating configuration and documentation files and verifying the directory structure, Git exclusions and Python version. The team is responsible for reviewing and testing all AI-generated work before accepting it.

## Commit 02 - FastAPI and health endpoint

OpenAI Codex helped configure backend dependencies, initialise FastAPI, implement the root and health endpoints and write automated tests. Codex investigated blocked package downloads and installed FastAPI and HTTPX from local caches. All eight test functions passed when run directly with TestClient. The pytest run and live Uvicorn verification remained pending because those packages were unavailable.

The developer subsequently installed the remaining dependencies manually, verified that all eight tests passed under pytest and confirmed successful Uvicorn startup.

## Commit 03 - Centralised configuration and CORS

OpenAI Codex helped integrate Pydantic Settings, validate environment values and frontend origins, configure FastAPI CORS middleware and write configuration and browser preflight tests. Codex verified the eight existing tests before editing, investigated package installation failures and checked Python compilation. The updated suite could not start because network restrictions prevented installation of pydantic-settings.

After the developer manually installed pydantic-settings, Codex verified version 2.16.4 and updated the dependency pin. The dependency check found no conflicts. All 45 pytest cases passed, including the eight original tests. Pytest reported an AnyIO deprecation warning and a cache permission warning. Codex also started Uvicorn locally, checked the API and documentation routes, verified CORS responses and preflight behaviour for allowed and unauthorised origins, and shut down the test server.

The developer later encountered Windows temporary directory permission errors in three tests. Codex configured a separate workspace for each pytest run and a cache under `backend/.pytest-tmp/`. Codex verified the temporary path and cleanup on Windows and reran all 45 tests successfully. Only the AnyIO deprecation warning remained.

## Commit 04 - Video uploads

OpenAI Codex implemented the multipart upload route, Pydantic response model, filename and MP4 checks, configurable size limit and chunked UUID-based storage. Codex generated tests using synthetic bytes and temporary directories, including interrupted writes and filename collisions.

Initial verification was blocked by a missing multipart package. After the developer installed python-multipart, Codex verified and pinned version 0.0.37 in the existing environment. The dependency check passed. Codex fixed a Windows environment variable length error by assigning short pytest IDs to upload rejection cases. All 45 previous and 25 new tests passed with the real multipart parser. Starlette emitted one AnyIO deprecation warning.

Codex ran Uvicorn locally and checked the root, health, Swagger UI, ReDoc and Videos OpenAPI registration. Live multipart requests with synthetic bytes verified distinct UUID filenames, exact file contents, the configured size boundary, rejection cleanup and a storage error without path disclosure. Codex checked Git exclusions and shut down the server. Temporary test files were removed.

## Commit 05 - OpenCV video processing

OpenAI Codex verified the installed OpenCV Headless and NumPy versions, integrated first-frame decoding, metadata extraction and duration checks into uploads, and added a UUID metadata endpoint. Codex implemented a context-managed BGR frame iterator with sampling, estimated timestamps and an RGB conversion helper.

Codex replaced signature-only success fixtures with OpenCV-generated mp4v clips and used a free-space box to preserve the exact size boundary test. Tests cover invalid metadata, corrupted files, duration boundaries, cleanup and frame sampling. All 96 tests passed with one Starlette/AnyIO deprecation warning. The dependency check passed.

Codex ran Uvicorn locally and verified Swagger registration, a multipart upload, byte preservation and matching metadata for a generated one-second video. Invalid signatures, truncated files and a 1.1-second clip under a one-second limit returned HTTP 400. Codex checked that rejections left the accepted file intact and confirmed the decoder diagnostics came from deliberately truncated inputs.

## Commit 06 - MediaPipe pose detection

The developer supplied and loaded the pretrained Lite model. Codex integrated the MediaPipe VIDEO API with CourtLab's RGB frame conversion and iterator, added a pose summary route and tests, and aligned the OpenCV pin with MediaPipe's installed contrib dependency. No packages were reinstalled.

All 106 pytest cases passed, including real inference on a generated clip without a person. A separate test used simulated landmarks to check first-detection selection. Codex also verified real inference on a local uploaded video. Sampling every fifth frame produced 18 detections. The live HTTP endpoint reported detections on all 86 frames at step one and returned 33 landmarks for the first pose. The source bytes were unchanged. XNNPACK initialized and the repeated sparsity warnings remained visible. Landmark accuracy was not evaluated.

## Commit 06B - Pose persistence and retrieval

Codex extended the MediaPipe integration using the installed PoseLandmark enum for all 33 IDs and names. Codex implemented incremental JSON writing, atomic replacement, paginated retrieval, automatic sampling, bounded inference and a manual model setup script. The original 106 test cases were retained with response assertions updated for the extended schema. All 127 tests passed. The existing Starlette/AnyIO warning remained. Offline tests covered failed downloads, local model validation, startup without a working model, storage failures, concurrent requests and pagination.

The setup command reused the existing model without downloading it. Codex ran live HTTP inference on the authorised 720 by 1280, 30 FPS clip with frame_step=1. All 86 processed frames had a detected pose. Codex compared each retrieved page to the saved JSON, verified all 2,838 landmark identifiers and names, checked finite numbers and increasing timestamps, and confirmed the source bytes were unchanged. This checks data handling and detection coverage. No independent accuracy study or custom training was performed.

## Commit 07 - Skeleton visualisation

Codex implemented an OpenCV body renderer, a JPEG preview endpoint and streamed FFmpeg video generation with inline playback and download. These routes reuse saved MediaPipe landmarks, filter unreliable points and match original frame indices. Optional interpolation covers short gaps between reliable samples. Codex implemented per-worker job limits, atomic output replacement and stale-result detection using an embedded pose JSON fingerprint.

Codex verified imageio-ffmpeg 0.8.2 and FFmpeg 9.0.2 with libx264, corrected frame iterator unpacking and tested no-landmark rejection before creating output files. All 159 tests passed with one existing Starlette/AnyIO warning. Tests used synthetic landmark fixtures, real H.264 encoding and failure scenarios.

For the authorised local clip, Codex generated a silent 720 by 1280 H.264 yuv420p MP4 at 30 FPS. All 86 frames had overlays from detected poses, with zero interpolated frames. Codex compared input bytes before and after, decoded the output, checked fast-start ordering and HTTP ranges, verified playback and seeking in headless Chromium, and inspected five JPEG previews. Overlapping and incomplete limbs were visible in some views. The exercise did not validate landmark or biomechanical accuracy.

## Commit 08 - Approximate 2D movement measurements

Codex implemented aspect-ratio-corrected pixel coordinates, joint angles, knee flexion, projected tilts and inclination, ankle spacing, and timestamp-based wrist motion from saved pose samples. Codex added configurable reliability checks, per-metric null reasons, projection warnings, statistical summaries, atomic JSON persistence and API retrieval with source fingerprint checks. Codex also created known-geometry fixtures and tests for sampling, missing values, corrupted data, stale results and failed writes.

All 212 tests passed, including the previous 159 cases. One Starlette/AnyIO deprecation warning remained. Codex verified live HTTP generation, summary retrieval, pagination and original-index lookups on the authorised clip. All 86 stored pose frames were processed. Of 1,634 possible scalar values, 1,398 passed the checks. A second atan2-based computation agreed with all 294 available internal joint angles. This tests arithmetic only. It does not establish anatomical accuracy.

Codex compared the upload, saved pose data and overlay bytes before and after processing. All were unchanged. No inference was repeated on this clip. Projected torso crossings appeared on frames 63 through 66. Frame 64 had unreliable left arm points and a short projected right forearm. Frame 85 had unreliable left arm points and insufficient projected ankle separation. The checks apply uniformly to all videos and frames. No stroke classification, scoring or coaching was added.

## Commit 09 - Single-forehand phase detection

Codex inspected the existing services and saved inputs and established a 212-test baseline. Codex implemented time-aware body-relative wrist signals, rule-based candidate ranking, phase and event estimates, reliability warnings, per-hand persistence and retrieval. Synthetic tests cover handedness, mirroring, scale, frame sampling, noise, tracking gaps, competing movements, truncated clips and storage errors. The complete suite passed 266 tests with one existing Starlette/AnyIO warning.

Codex ran live HTTP analysis for both hands using stored data. Source hashes for the video, poses, measurements and overlay remained unchanged. No new inference was performed on the authorised clip. The overlay contact sheet supports right-handed play. The right-hand timeline was partial, with take-back at frames 1-34, forward swing at 34-45 and projected follow-through at 45-53. The motion estimate centred on frame 45 with a window of 42-48. The racket still trailed the wrist in the preview, and the arm continued wrapping after frame 53. The alternative left-hand run selected an earlier non-playing-arm burst. Neither run established stable preparation or recovery.

Codex inspected generated trajectory, speed and timeline plots and key frame previews, investigated an onset error on truncated synthetic data and documented the heuristic limitations. No exact impact, stroke classification or independently validated accuracy is claimed. Local diagnostics are excluded from Git.

## Commit 09 - Research-informed technique evaluation

Codex reviewed existing measurement and phase contracts and checked the 266-test baseline. It reviewed published material linked in [TECHNIQUE_EVALUATION.md](TECHNIQUE_EVALUATION.md), including the closed-stance knee study abstract, and proposed descriptive rules and provisional engineering safeguards. No third-party classifier was integrated.

Codex implemented the 20-rule engine, five API operations, per-hand storage and 50 additional tests. The full backend suite passed 316 tests with one existing Starlette/AnyIO deprecation warning. Codex ran live HTTP requests against the authorised saved right-hand analysis, generated local plots and inspected the combined overview. No pose inference, measurement generation or phase detection was repeated on that recording. The result was partial with 17 neutral observations. This exercise establishes regression behaviour only.

## Commit 10 - Reference Similarity Score

Codex inspected the committed evaluation engine at 932331e and ran the 316-test baseline. It implemented the read-only reference catalog, comparison and aggregation logic, evidence gates, persistence, API and 69 additional tests. The full suite passed 385 tests with one pre-existing Starlette/AnyIO warning. The engineering choices and synthetic examples are described in [TECHNIQUE_SCORING.md](TECHNIQUE_SCORING.md).

Codex verified live HTTP behaviour with the existing right-hand evaluation and an empty catalog. No real score was returned. A separate in-memory engineering exercise used an invented test profile and hypothetical recording conditions. Test profiles were confined to test code and temporary test storage. No dataset was downloaded, no real reference profile was generated and no coach or scientific validation was performed.

## Commit 11 - Offline THETIS preparation

Codex inspected the original paper, repository metadata, six RGB trees and indexed secondary research. It built a pinned 24-file metadata plan, a bounded downloader, AVI validation, cached pose processing, masked sequences, 44 stroke-independent features, participant splits and experimental profile generation. The Commit 10 evidence gate was extracted for shared use without changing thresholds.

All 385 backend and 35 offline tests passed. A temporary blank AVI exercised the existing model and cache. A single real download probe failed with Windows socket error 10013. No THETIS video was processed, no real reference profile was generated and no model was trained. See [DATASET.md](DATASET.md) for permissions, sources, synthetic verification and unresolved work.

## Commit 11B - Forehand-only dataset preparation

Codex filtered the pinned THETIS metadata, identified three duplicate pairs, preserved the participant reservations and prepared masked sequences and binary expertise inputs. It ran the dry run and processed 16 existing forehands, generated training diagnostics and verified that incomplete data fails readiness. No bulk transfer, external upload, training, stroke classifier or change to scoring thresholds occurred. Hand estimates are unverified. No profile passed the evidence requirements. See [DATASET.md](DATASET.md).

## Commit 12 - Offline classification experiment

Codex implemented read-only development validation, grouped tuning, experimental export and a separate final evaluation command. It checked training and validation against local source features, inspected frozen test metadata and headers, generated distribution charts and calculated the majority reference directly. Package installation was blocked by Windows socket error 10013. No learned results, model export, held-out feature analysis or test performance are claimed. See [MODEL_TRAINING.md](MODEL_TRAINING.md).

## Commit 13 - Automated backend MVP

Codex connected existing analysis services, implemented rule-based feedback, optional local inference, result caching and API tests, and documented the frontend workflow. It verified the authorised recording via a fresh local upload, checked feature parity on one training example and read the existing final metrics. No classifier retraining or new held-out evaluation occurred. HTTP range playback and frame seeking were checked. Browser automation did not return a playback result.

## Personalised coaching

Codex inspected the existing pipeline and saved development evaluations, consulted USTA, ITF and repository research, implemented coaching selection and presentation, and added synthetic regressions and documentation. No training, split changes or held-out tuning occurred.

## Local deployment preparation

Codex prepared the allowlisted Docker build, same-origin UI, production storage and request controls, acceptance scripts and regressions. It checked wheel listings and ran the staged application on Windows using the existing development clip and trusted classifier. The development team subsequently completed two constrained Docker tests. Codex documented the team-provided measurements, linked the second test screenshots and recorded the MediaPipe library fix and Windows build workaround. The results cover local Docker only. Hosted Render performance remains unverified.
