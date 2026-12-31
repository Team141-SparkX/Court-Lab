# CourtLab API

Run from the repository root on Windows with Python 3.12. Skip virtual environment creation if it exists.

```powershell
Set-Location .\backend
if (!(Test-Path .\.venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
if (!(Test-Path .\models\pose_landmarker_lite.task)) { & $python scripts/download_pose_model.py }
& $python -m pip check
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Use one worker. Open http://127.0.0.1:8000/docs and follow the [frontend contract](../docs/submission-4/FRONTEND_API_GUIDE.md). FFmpeg comes from imageio-ffmpeg. Keep private uploads and outputs local. The root .env accepts the settings in .env.example.

Optional development classifier setup from backend, before starting Uvicorn, requires the trusted local export and its adjacent JSON files. Leave ML_ENABLED false for ordinary use. Do not train or download a replacement.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r ..\ml\requirements-training.txt scipy==1.18.1 scikit-learn==1.10.0 joblib==1.6.0 threadpoolctl==3.8.0
$env:ML_ENABLED = 'true'
$env:ML_MODEL_PATH = '../ml/artifacts/models/forehand_classifier.joblib'
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run regressions from backend. The offline suite needs the ML dependencies.

```powershell
& .\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --basetemp=".pytest-tmp/run-$([guid]::NewGuid())"
Set-Location ..\ml
& ..\backend\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --basetemp="artifacts/tests-$([guid]::NewGuid())"
```

## Personalised coaching

Saved snapshots refresh feedback in memory from the evaluation. No pose rerun or snapshot rewrite is needed to see eligible cues. See [coaching rules](../docs/submission-4/COACHING_RULES.md).
