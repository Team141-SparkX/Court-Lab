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
