# CourtLab single-service deployment

The team successfully deployed Docker **v1.0.0** to [Render](https://courtlab-6adc.onrender.com/) and manually tested video analysis there.

For **v1.0.1**, Team 141 successfully built the Docker image with the integrated frontend, tested it locally, pushed it to Docker Hub and deployed it on Render. The team manually tested the hosted application after deployment. See the [current automated results](../../README.md#verification).

**Both previous local Docker tests passed.** CourtLab completed six analyses of the same short forehand. The second test reached the full 512 MiB memory limit. These measurements describe local capacity only.

## Constrained Docker results

The linux/amd64 image combined the React frontend and FastAPI backend and measured 1,801,716,571 bytes. Both tests used 512 MiB of memory and 0.5 CPU. Each test analysed the same 2.867-second, 86-frame right-handed forehand three times.

| Metric | Test 1 | Test 2 |
| --- | ---: | ---: |
| Startup | 2.41 s | 3.29 s |
| Initial memory | 82.46 MiB | 91.13 MiB |
| Peak memory | 356.75 MiB | **512 MiB** |
| Analysis 1 | 8.58 s | 8.00 s |
| Analysis 2 | 7.23 s | 6.92 s |
| Analysis 3 | 7.64 s | 7.24 s |
| Average analysis time | 7.82 s | 7.39 s |
| Successful analyses | 3/3 | 3/3 |
| Out-of-memory kills | 0 | 0 |
| Restart and model loading | Passed | Passed |

Both tests detected a pose in all 86 frames (100% coverage). Stroke analysis was partial in both tests. Full pose coverage alone does not establish that every stroke phase was detected. Both tests returned `expert_pattern`, generated the skeleton overlay and personalised coaching, and verified temporary session expiry.

### Evidence from test 2

Both screenshots below document the second constrained Docker test.

![Test 2 container startup and initial memory](evidence/deployment/docker-startup.png)

![Test 2 analysis results and memory verification](evidence/deployment/docker-analysis-memory-verification.png)

## Prepare a private build

Use Docker Desktop with Linux containers and a local, trusted builder. Check the following ignored files from the original trusted export. A Git checkout alone is insufficient.

| Local file | Container destination |
| --- | --- |
| backend/models/pose_landmarker_lite.task (5,777,746 bytes) | /srv/backend/models/pose_landmarker_lite.task |
| ml/artifacts/models/forehand_classifier.joblib (20,556 bytes) | /srv/ml/artifacts/models/forehand_classifier.joblib |
| model_metadata.json, feature_schema.json and class_mapping.json beside the classifier | Same directory as the packaged classifier |

The root .dockerignore allows selected application sources, inference modules, dataset_config.json required by those imports, dependencies and these five files. It excludes recordings, training reports, predictions, caches, .env and development storage. Keep the Docker cache and image private. The build checks the pose SHA-256, ML availability and ID, and libx264 support. The original loader verifies classifier checksum, schema, mapping, pipeline and exact versions. Checksums alone cannot authenticate untrusted joblib files.

## PowerShell from the repository root

Confirm docker info shows a functioning local Linux engine before building.

~~~powershell
docker context show
docker info
Get-FileHash backend/models/pose_landmarker_lite.task,ml/artifacts/models/forehand_classifier.joblib
docker build --platform linux/amd64 -t courtlab .
docker image inspect courtlab --format '{{.Size}}'
docker run --rm -p 127.0.0.1:8080:8000 courtlab
~~~

Open http://127.0.0.1:8080 and check upload, review, hash navigation, seeking and overlay switching. Check /docs, /health and /api/v1/ml/status. Health is lightweight. ML should return available, thetis-forehand-c3837a880299 and experimental true. Stop the foreground container with Ctrl+C before testing.

Use the existing backend Python environment with HTTPX on the host. This example uses the authorised local demo. Never substitute a training or held-out clip.

~~~powershell
$clip = '.\backend\uploads\0b616342-57c6-4e31-b583-90589b696784.mp4'
& .\backend\scripts\test-container.ps1 -Clip $clip
& .\backend\scripts\test-container.ps1 -Clip $clip -Constrained
~~~

Each run starts a fresh local container, prints image bytes, measures time to health after Docker returns, tests compiled assets, API, ML and three fresh uploads. It requires detected frames, phases, measurements, coaching, classification, overlay and HTTP 206 ranges for both videos. Test retention is 20 seconds. Check that the runtime file listing is empty after expiry. The script checks restart, health and model identity and removes only the container it created.

Compare docker stats with cgroup v2 memory.current, memory.peak if available and memory.events. Memory values are bytes. Look for increasing post-run usage, oom_kill, OOMKilled, exit 137 or lost overlays. FFmpeg can be killed separately. The CPU limit is an approximation. Try larger authorised clips before relying on the full upload limits.

For manual monitoring, start this container on a free port and use another terminal for the checks.

~~~powershell
docker run --name courtlab-limit --memory=512m --memory-swap=512m --cpus=0.5 -p 127.0.0.1:8080:8000 courtlab
~~~

~~~powershell
docker stats --no-stream courtlab-limit
& .\backend\.venv\Scripts\python.exe .\backend\scripts\check_deployment.py .\backend\uploads\0b616342-57c6-4e31-b583-90589b696784.mp4 --container courtlab-limit --repeat 3
docker inspect --format '{{json .State}}' courtlab-limit
docker stop courtlab-limit
docker rm courtlab-limit
~~~

## Image and configuration

Node 24 LTS builds the UI with npm ci. Python 3.12.10 slim Bookworm serves the compiled root, favicon and assets alongside API routes with one Uvicorn worker as UID 10001. The model checks the exact Python patch and Matplotlib version. Keep those pins. Review security updates before public use. New Python patches need a compatible approved model release.

Published Linux AMD64 wheels were checked for [MediaPipe](https://pypi.org/project/mediapipe/1.5.0/#files), [OpenCV](https://pypi.org/project/opencv-contrib-python/5.1.0.95/#files), [NumPy](https://pypi.org/project/numpy/2.6.0/#files), [SciPy](https://pypi.org/project/scipy/1.18.1/#files), [scikit-learn](https://pypi.org/project/scikit-learn/1.10.0/#files), [Matplotlib](https://pypi.org/project/matplotlib/3.11.2/#files) and [imageio-ffmpeg](https://pypi.org/project/imageio-ffmpeg/0.8.2/#files). Other direct pins have universal wheels. The [headless wheel](https://pypi.org/project/opencv-contrib-python-headless/5.1.0.95/#files) has a different package name from MediaPipe's required opencv-contrib-python. Keep a single cv2 provider with Linux shared libraries. The Docker build requires binary wheels and runs pip check. Direct pins do not lock all transitive packages.

| Variable | Container setting |
| --- | --- |
| PORT | 8000 fallback on 0.0.0.0, accepts host-provided port |
| APP_ENV, DEBUG | production, false. Use one process and instance. |
| FRONTEND_URL | https://courtlab.invalid placeholder for same-origin mode. Set the real HTTPS origin for hosting. CORS permits the configured origin. Local development retains Vite origins. |
| VITE_API_ORIGIN | Unset uses the page origin for production API and video URLs. For separate hosting supply --build-arg VITE_API_ORIGIN=https://api.example.org during build. Vite development defaults to http://127.0.0.1:8000. |
| ML_ENABLED, ML_MODEL_PATH, POSE_MODEL_PATH | true and absolute paths above |
| MAX_VIDEO_SIZE_MB, MAX_VIDEO_DURATION_SECONDS | 50 MiB, 30 seconds |
| RETENTION_SECONDS | Positive integer, 3600 default |
| UPLOAD_DIR, POSE_OUTPUT_DIR, OVERLAY_OUTPUT_DIR, MEASUREMENT_OUTPUT_DIR, PHASE_OUTPUT_DIR, EVALUATION_OUTPUT_DIR, ANALYSIS_OUTPUT_DIR, SCORE_OUTPUT_DIR | Production overrides these development paths with uploads, poses, overlays, measurements, phases, evaluations, analysis and scores respectively under /srv/backend/runtime. Never store persistent files there. |
| COURTLAB_ENCODER_THREADS | 1 in Docker, 2 locally. Compressed bytes can differ. CRF and frame sampling are unchanged. |
| OMP_NUM_THREADS, OPENBLAS_NUM_THREADS, MKL_NUM_THREADS, NUMEXPR_NUM_THREADS, OPENCV_FOR_THREADS_NUM, OPENCV_FFMPEG_THREADS | 1 each. MALLOC_ARENA_MAX is 2. |

The server copies spooled uploads in 64 KiB chunks, decodes incrementally, closes captures and per-video landmarkers, streams overlay frames and caches the classifier. It releases raw pose bytes early and reads measurements later for inference. Full-frame pose and measurement objects still grow with frame count.

## Privacy and security

Production checks for expired UUID sessions at startup and every 60 seconds or sooner for short retention. The newest artifact determines expiry. Reads do not renew it. Active API requests including streams and background jobs defer cleanup. Sustained traffic can delay it. Cleanup skips links and development directories. API responses request private no-store caching. Browser history may outlive recordings. Reupload expired sessions.

Fixed-length POSTs only. Allow 64 KiB multipart overhead above the file limit and 64 KiB for control messages. Concurrent writes receive 429. Existing checks cover MP4 extension, content type, signature, metadata and first-frame decoding. They cannot bound decoded resolution, hostile codecs, repeated uploads or disk consumption. Use controlled, consented demos. A UUID link grants access without authentication. Do not share links or logs. Add upstream rate, time and storage controls before public exposure.

## Render release procedure

[Render Free](https://render.com/docs/free) can lose local files on restart, redeploy or spin-down. A local Docker restart may preserve its writable layer. Use [private image deployment](https://render.com/docs/deploying-an-image) only after clearance and cost review. Tag the tested linux/amd64 image with a unique release, authenticate to a supported private registry, push privately and record the digest. Select an existing-image Web Service, specify the image and a read-only registry credential, select Free if within budget, retain the image command, set FRONTEND_URL and configure /health. Verify ML separately.

The [THETIS README](https://github.com/THETIS-dataset/dataset/blob/main/README.md) requests citation. [Dataset rights review](DATASET.md) leaves derived classifier distribution and hosting unresolved. [MediaPipe source terms](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE) alone cannot establish redistribution rights for this [Pose Landmarker Lite bundle](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker). Confirm model permissions and bundled FFmpeg/libx264 and other licence obligations before transferring even a private image to a third party.

## Build troubleshooting

- **MediaPipe initialisation.** Adding `libegl1` and `libgles2` to the Debian runtime image resolved the initialisation errors. Keep both libraries in the runtime stage when rebuilding.
- **Windows pytest cache permissions.** Docker encountered a permission error while reading pytest cache files in the working tree. The workaround was to build from a clean temporary directory. Copy the Dockerfile, .dockerignore and allowlisted files into it, preserving their relative paths and including all five ignored model artifacts. Leave pytest caches and temporary test directories behind. Run the build from the temporary directory, then run the host-side checks from the original checkout.

## Earlier Windows smoke test and local fallback

Windows production-mode smoke test in an isolated copy of the allowlisted application with compiled assets, one authorised 2.867-second clip uploaded three times, six-second test retention and preloaded classifier. Health ready in 2.33 s. Worker working set before ML 112.2 MiB. After successive runs 228.4, 230.1 and 231.0 MiB. Worker peak 312.1 MiB. Poll-observed analyses took 3.06, 3.06 and 3.41 s. Each returned 86/86 detections, partial results, coaching, expert_pattern, overlay and both video ranges. All session files expired. These measurements exclude the FFmpeg subprocess and Linux container overhead. Longer tests are needed for memory stability.

For pipe errors, use a Windows account authorised for Docker Desktop and confirm docker info works. For model errors check paths, versions and all five trusted files without weakening validation. For a local demonstration follow [backend ML setup](../../backend/README.md) and [Vite setup](../../frontend/README.md), skipping installation when dependencies already exist.
