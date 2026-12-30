# CourtLab offline research workspace

The MVP analyses forehands only. Automatic stroke classification is outside scope. The legacy RGB pilot remains available for regression checks. No training or FastAPI startup is required. Read the [dataset, rights and verification record](../docs/submission-4/DATASET.md) before working with footage. The CLI imports the existing backend package in this checkout. It never queries production upload or analysis directories.

## Windows PowerShell

Run from the repository root with the existing Python 3.12 environment and backend/models/pose_landmarker_lite.task. The dependency file references the pinned backend stack. Dataset preparation needs only the backend stack. For model experiments use the Commit 12 instructions below. For a fresh machine without the virtual environment only, run `py -3.12 -m venv backend\.venv` followed by `& .\backend\.venv\Scripts\python.exe -m pip install -r .\ml\requirements.txt`. Supply the existing compatible model separately.

```powershell
Set-Location .\ml
$python = '..\backend\.venv\Scripts\python.exe'
& $python -m pip check
& $python -m pytest -q
& $python -m courtlab_data inspect
& $python -m courtlab_data download --dry-run --limit 24
```

## Commit 11B forehands

After the environment setup above, use these commands from ml. The first command works offline. Run the second only for authorised acquisition. Processing works on a partial download. Verification returns nonzero until the full unique set is usable and aligned.

```powershell
& $python -m courtlab_data download --forehand-only --dry-run
& $python -m courtlab_data download --forehand-only
& $python -m courtlab_data process --forehand-only --length 32 --seed 2026
& $python -m courtlab_data verify --forehand-only
Get-Content -Raw .\data\processed\forehand\dataset_summary.json
Get-Content -Raw .\artifacts\reports\forehand\references.json
```

config/forehand.json contains the two original directory listings from the pinned catalogue. The named selection ignores pilot limits and uses the same verified raw paths. Rerun after interruption. Remaining bytes budget entire unfinished files, excluding extra space for poses and exports. A conflicting completed file is reported and preserved. Check data/manifests/forehand.json for transfer errors. Run one command at a time.

The first process freezes all 55 assignments in data/manifests/forehand_reserved.json before decoding. Preserve this file and config/pilot_reservations.json. Pose cache hits skip inference. Bump POSE_VERSION when changing extraction. Derived measurements and arrays rebuild on each run. A new VIDEO landmarker handles each uncached recording. Native info logging is reduced where supported. Errors remain visible.

Under data/processed/forehand, feature_names.json orders X columns and class_mapping.json defines y (0 beginner, 1 expert). For each train, validation and test suffix, split_manifest.json lists metadata in exactly the same order as X, y, feature_mask, sequences, mask, times, confidence and interpolated NPY files. Use np.load with allow_pickle=False and mmap_mode="r". Verification compares each row to its NPZ, checks dimensions, masks, target mapping, identity, group isolation and completeness. Treat dataset_summary.json ready=false as a stop signal for training.

Under artifacts/reports/forehand, plan.json describes the full selection and reservations. quality.json describes actual splits, training feature statistics and failures. recordings.json includes visibility, FPS, usability, hand evidence and independent exclusions. coverage.png and four possible skeleton sheets use training recordings only. references.json is the current experimental profile inventory. Use checksums from data/manifests/forehand_validated.json for the review format below.

The separate training package compares participant expertise groups on unseen people. Group membership cannot grade a swing or change biomechanical scoring. To omit recording-condition indicators, apply courtlab_data.arrays.columns(["duration_s", "coverage"]) to X columns consistently. Decide exclusions and fit any imputation using training data only. Use validation for model comparison and reserve test for one final evaluation. No estimator is fitted here.

## Legacy pilot

The shipped pilot metadata works offline. Refresh the full six-directory metadata catalog for custom selections on a network with GitHub access. The revision stays pinned. This is metadata only.

```powershell
& $python -m courtlab_data inspect --refresh
& $python -m courtlab_data download --dry-run --labels foreflat foreopen --participants p32 p33 p34 --expertise expert --limit 6
```

For authorised local research, run the default pilot on a network allowing raw.githubusercontent.com. No refresh is necessary for the default 24. Retry the same command after failures. Repeating it verifies completed AVI files and requests byte ranges for partial files. The download command selects the current manifest. A new selection replaces the manifest while retaining previous raw files. Do not change the selection after reserving participants.

```powershell
& $python -m courtlab_data download --limit 24
if ($LASTEXITCODE -eq 0) {
    & $python -m courtlab_data process --length 32 --seed 2026
}
```

Without --forehand-only the pilot limit remains 24 per invocation. Use one command at a time. The processor requires the complete selection before reserving splits. Read artifacts/reports/validation.json and splits.json before interpreting results. Reprocessing reuses successful pose caches and checks the saved participant assignment. The latest index and reference report identify current outputs. Old unlisted artifacts may remain after a rerun.

## Local files

| Path beneath ml | Purpose |
|---|---|
| config/dataset_config.json | Pinned revision, original directories, separate class mapping, gap, length, seed |
| config/pilot.json | Public metadata tuples of filename, byte size and Git blob ID |
| data/raw/VIDEO_RGB/ | Original verified AVI files |
| data/manifests/catalog.json | Optional directory metadata cache |
| data/manifests/pilot.json | Current transfer log, URLs, labels, hashes and errors |
| data/manifests/validated.json | Decode metadata and validation decisions |
| data/manifests/reserved.json | Frozen participant assignment |
| data/manifests/reviews.json | Optional private evidence and measurement resolutions |
| data/interim/{uuid}.json | Raw 33-landmark poses by source, bytes and model fingerprint |
| data/processed/ | Run configuration, ordered feature schema, labelled index and per-recording NPZ |
| artifacts/reports/ | metadata.json, plan.json, validation.json, splits.json, pose.json, references.json and non-test previews |
| artifacts/references/ | Isolated experimental profiles that passed scoring checks |

## Review input

The first processing pass can prepare classifier inputs without any reviews. Use the checksum from validated.json to bind an independent recording review to the exact bytes. Unknown hand, unreviewed camera or missing evidence disqualifies a recording from reference work. Document reliable handedness and camera evidence without personal information. Specify unit-matched minimum meaningful resolution for each metric using repeatability evidence independent of test participants. No defaults are invented. Replace the following placeholders in data/manifests/reviews.json only after review.

```json
{
  "recordings": {
    "<recording_id>": {
      "checksum": "<SHA-256>", "confirmed": false,
      "handedness": null, "camera": null, "conditions": null,
      "evidence": "<private assessment record>"
    }
  },
  "resolutions": {
    "<rule_id>": {
      "value": null, "unit": "<exact scoring registry unit>",
      "evidence": "<repeatability analysis and scope>"
    }
  }
}
```

For confirmed reviews set confirmed to true and choose left or right, side/front/rear/oblique and fixed_full_body or fixed_upper_body. Open stance does not imply topspin. Use resolutions only across compatible conditions supported by the evidence. Rerun the same process command. Reports record rejection reasons and the list of currently usable profiles. Do not copy these profiles into backend/reference_profiles.

## Future Colab preparation

Keep the checkout layout and use a compatible Python environment. Confirm data rights for cloud processing first. Only transfer authorised private files and retain the same split manifest and feature schema. Load NPZ with allow_pickle=False. Stack xy arrays only for records marked usable in the index. Preserve mask, confidence and interpolated separately. Select features exclusively through feature_schema.json. Never feed identity, labels or partition metadata to the estimator. Use training participants only for future imputation or scaling and keep the test partition sealed. No Colab run or model training was performed.

## Commit 12 offline training

Read [the research protocol](../docs/submission-4/MODEL_TRAINING.md) first. Use the existing local frozen dataset. Do not run download or process to reproduce this experiment. Start at the repository root in Windows PowerShell.

```powershell
Set-Location .\ml
$python = '..\backend\.venv\Scripts\python.exe'
& $python -m pip install --only-binary=:all: -r requirements-training.txt
& $python -m pip check
& $python -c "import numpy, scipy, sklearn, joblib, matplotlib; from courtlab_training.inference import versions; print(versions())"
& $python -m pytest -q -p no:cacheprovider --basetemp="artifacts/tests-$([guid]::NewGuid())"
& $python -m courtlab_training inspect
& $python -m courtlab_training train --quick
& $python -m courtlab_training train --seed 2026
& $python -m courtlab_training verify
Get-Content -Raw .\artifacts\training_reports\validation.md
```

Stop on errors. The quick run writes smoke results only. Full training saves the validated training-only fit, with its imputer and any scaler. Check the confusion matrices, player counts, subgroup results, importance uncertainty and condition-only comparisons before deciding whether to evaluate. Predictions use courtlab_training.inference.predict(values, names) with one original 44-element vector and its exact ordered names. Only use trusted local artifacts. A predicted expertise category has no role in technique scoring.

**Reserved for a later decision after validation review.** This command consumes the held-out partition once and records the result.

```powershell
& $python -m courtlab_training evaluate --confirm-final
```
