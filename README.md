# CourtLab

**SparkX 2026 · Submission 4 · Team 141**

CourtLab turns a short tennis forehand recording into a replay with movement measurements, stroke phases and personalised practice suggestions.

## Project Access

| Resource | Link |
| --- | --- |
| Live application | [Open CourtLab on Render](https://courtlab-6adc.onrender.com/) |
| Demonstration video | [Watch on Google Drive](https://drive.google.com/file/d/1HWecr1ogJawT4sfpiRLWOR4pBIsDTCxu/view?usp=sharing) |
| Sample forehand recording | [Download the MP4](seed/sample%20video%20to%20use.mp4?raw=true) |
| Sample testing instructions | [Test the right-handed forehand](seed/README.md) |

Team 141 deployed Docker **v1.0.1** to Render and manually tested the hosted application.

[Deployment evidence](docs/submission-4/DEPLOYMENT.md) · [AI usage declaration](docs/submission-4/AI_USAGE.md)

## Problem and approach

Players reviewing their own footage can struggle to identify when a movement changed or what to try next. CourtLab links observations to evidence in the recording. Players can replay a phase, inspect the supporting measurements and choose a drill for the next practice session.

## MVP walkthrough

1. Open the recording guide and capture one complete forehand with the player visible. Use footage you have permission to process.
2. Choose **New analysis**, select the hitting hand and upload an MP4 up to 50 MB and 30 seconds with the default settings.
3. Follow analysis progress. If polling times out, use **Retry analysis** to resume checking the job.
4. Seek to a detected phase or keyframe. Compare the original video with the skeleton overlay when available. Inspect camera-view measurements and their coverage.
5. Review prioritised coaching cues, supporting timestamps and suggested drills. Partial results and recording advice help identify when to film again.
6. Reopen a review from browser history while its files remain on the server.

## Architecture

~~~mermaid
flowchart TD
    UI[React client] -->|MP4 and hitting hand| API[FastAPI]
    UI -->|Poll status and request review| API
    API --> Job[Background analysis]
    Job --> CV[OpenCV and MediaPipe Pose Landmarker]
    CV --> Overlay[FFmpeg H.264 overlay]
    CV --> Motion[2D measurements and phase detection]
    Motion --> Rules[Technique rules and coaching]
    CV -.-> ML[Optional experimental classifier]
    Overlay --> Files[(Local session files)]
    Rules --> Files
    ML -.-> Files
    Files --> API
    API -->|Review JSON and video ranges| UI
~~~

One Uvicorn worker coordinates analysis and file access. The pipeline tracks 33 pose landmarks, calculates 19 projected measurements and applies 20 descriptive rules. Coaching works independently of the classifier. Docker serves the compiled UI and API from one origin.

| Location | Contents |
| --- | --- |
| [frontend/](frontend/README.md) | React UI, Vite configuration through npm scripts, public media and Node tests |
| [backend/](backend/README.md) | FastAPI routes, analysis services, model setup scripts and pytest suite |
| [ml/](ml/README.md) | Offline data preparation, experimental training, inference and tests |
| [docs/submission-4/](docs/submission-4/) | Methods, evidence, limitations and disclosures |
| [Dockerfile](Dockerfile) and [.dockerignore](.dockerignore) | Multi-stage image and explicit build allowlist |

## Fresh-clone setup

Use Windows PowerShell with Git, the Python launcher, **Python 3.12.10**, **Node.js 26.9.0** and **npm 11.19.1** to match the verified local environment. Internet access is needed for packages and the public pose model. The core workflow requires no private dataset, classifier or training run.

The [backend pins](backend/requirements.txt) include FastAPI 0.128.8, Uvicorn 0.40.0, OpenCV Contrib 5.1.0.95, NumPy 2.6.0, MediaPipe 1.5.0 and imageio-ffmpeg 0.8.2, which supplies FFmpeg. The [frontend lockfile](frontend/package-lock.json) resolves React and React DOM 19.3.1, Lucide React 0.468.0 and Vite 6.4.6.

~~~powershell
git clone --branch main https://github.com/Team141-SparkX/Court-Lab.git
Set-Location Court-Lab
if (!(Test-Path .env)) { Copy-Item .env.example .env }
~~~

Use the branch containing Submission 4. If already checked out, start at the repository root and skip cloning.

### Environment

Set these entries in the root .env file. Empty entries use backend defaults. Keep local settings private.

~~~dotenv
APP_ENV=development
FRONTEND_URL=http://127.0.0.1:3000
ML_ENABLED=false
~~~

See [.env.example](.env.example) for upload limits, output paths, pose settings and retention. The frontend defaults to http://127.0.0.1:8000 in development and the page origin in production. For a separate API, set VITE_API_ORIGIN in the frontend shell before starting Vite or building and allow the UI origin through FRONTEND_URL.

### Backend and MediaPipe

Run in the first terminal from the repository root.

~~~powershell
Set-Location backend
py -3.12 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
& $python -m pip check
& $python scripts/download_pose_model.py
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
~~~

The [setup script](backend/scripts/download_pose_model.py) checks for a usable model and downloads Google's Pose Landmarker Lite float16 version 1 if needed. The default destination is backend/models/pose_landmarker_lite.task. Set POSE_MODEL_PATH for another local path. Check [health](http://127.0.0.1:8000/health) and [API documentation](http://127.0.0.1:8000/docs).

### Frontend

In a second terminal from the repository root, run the following and open [CourtLab locally](http://127.0.0.1:3000).

~~~powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
~~~

### Optional experimental ML

Leave ML_ENABLED disabled unless you have an authorised, trusted export. The private classifier and metadata are excluded from Git. Install the ML dependencies in the verification section, then follow the [backend instructions](backend/README.md) to enable ML_ENABLED and set ML_MODEL_PATH to ../ml/artifacts/models/forehand_classifier.joblib relative to backend. Place model_metadata.json, feature_schema.json and class_mapping.json beside it. Restart the API. Never load untrusted joblib files.

## Docker deployment

The existing production build requires the private export even if you intend to disable ML at runtime. It verifies model identity during the build. Use the local setup above for a public checkout. With the [required private files](docs/submission-4/DEPLOYMENT.md#prepare-a-private-build) and Docker Desktop in Linux container mode, run from the root.

~~~powershell
docker build --platform linux/amd64 -t courtlab:v1.0.1 .
docker run --rm -p 127.0.0.1:8080:8000 courtlab:v1.0.1
~~~

Open http://127.0.0.1:8080. The image builds with Node 24 and runs Python 3.12.10. Keep images private and confirm permissions before transfer. For Render, use a private image service, set FRONTEND_URL to the public HTTPS origin, retain the image command and configure /health. The server reads PORT. See the [deployment procedure and memory evidence](docs/submission-4/DEPLOYMENT.md).

## Verification

**Current local integration results · 2 January 2027**

| Check | Result |
| --- | --- |
| Backend pytest | 415 passed, 2 warnings |
| Offline ML pytest | 61 passed, 2 warnings |
| Frontend Node tests | 20 passed |
| Vite production build | Passed |

All 496 tests passed. Warnings concerned pytest cache configuration with the cache plugin disabled, Starlette's AnyIO alias and scikit-learn's logistic regression parameter. These checks cover local integration. The team separately tested Docker v1.0.1 locally and manually verified the deployed application on Render.

Run from the repository root after setup. The ML suite uses additional scientific packages. No private export or dataset preparation is required for these commands.

~~~powershell
$python = (Resolve-Path .\backend\.venv\Scripts\python.exe).Path
& $python -m pip install -r ml/requirements-training.txt scipy==1.18.1 scikit-learn==1.10.0 joblib==1.6.0 threadpoolctl==3.8.0
Set-Location backend
& $python -m pytest tests -q -p no:cacheprovider --basetemp=".pytest-tmp/run-$([guid]::NewGuid())"
Set-Location ..\ml
& $python -m pytest tests -q -p no:cacheprovider --basetemp="artifacts/tests-$([guid]::NewGuid())"
Set-Location ..\frontend
npm.cmd test
npm.cmd run build
~~~

## Scope and limitations

- A single camera provides projected angles. Occlusion, framing and camera position affect reliability. Contact is an estimated time window. The current workflow withholds reference similarity scores.
- The experimental classifier compares movement patterns with participant groups. It cannot establish skill level, stroke correctness or injury risk.
- Production files normally expire after one hour and may disappear sooner on restart. Anyone with a recording link may access it. Keep originals and use consented footage only.
- A previous local Docker test reached the 512 MiB limit with a short clip. Longer recordings and concurrent demand remain capacity risks.

Read the [limitations](docs/submission-4/LIMITATIONS.md), [backend workflow](docs/submission-4/BACKEND.md), [frontend API guide](docs/submission-4/FRONTEND_API_GUIDE.md), [technique evaluation](docs/submission-4/TECHNIQUE_EVALUATION.md) and [scoring methodology](docs/submission-4/TECHNIQUE_SCORING.md).

## Research and AI disclosure

Team 141 acknowledges Gourgari, Goudelis, Karpouzis and Kollias for the 2013 THETIS tennis dataset. See the [dataset and permissions review](docs/submission-4/DATASET.md) and [classifier experiment](docs/submission-4/MODEL_TRAINING.md). Research availability alone does not establish permission for training, redistribution or hosted inference. The [coaching rules](docs/submission-4/COACHING_RULES.md) cite USTA, ITF and biomechanics research.

Team 141 used ChatGPT and OpenAI Codex for planning, implementation, debugging, tests and documentation. Codex generated substantial portions of the code. Team members also programmed manually, selected changes, evaluated results and tested the application. See the [full AI usage declaration](docs/submission-4/AI_USAGE.md).

## Earlier submissions

[Submission 1 proposal](docs/Submission%201/CourtLab%20SparkX%20Proposal.pdf) · [Submission 2 prototype](docs/Submission%202/README.md) · [Submission 3 report](docs/Submission%203/Team141_submission3.pdf)
