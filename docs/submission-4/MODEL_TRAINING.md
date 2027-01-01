# Commit 12 | THETIS forehand expertise experiment

## Question and scope

Can bilateral movement features distinguish the participant groups in THETIS on unseen players? Class 0 denotes beginner and 1 denotes expert. A group prediction cannot establish stroke correctness, professional skill, ranking, injury risk, coaching credentials or a technique probability. CourtLab's biomechanical reference scoring remains independent.

Source: Sofia Gourgari, Georgios Goudelis, Konstantinos Karpouzis and Stefanos Kollias (2013), [THETIS: Three Dimensional Tennis Shots a Human Action Dataset](https://www.cv-foundation.org/openaccess/content_cvpr_workshops_2013/W08/papers/Gourgari_THETIS_Three_Dimensional_2013_CVPR_paper.pdf), IEEE CVPR Workshops, pp. 676-681. See [pinned source and rights review](DATASET.md). Keep recordings, derived data, models and reports private. Research availability does not establish deployment, redistribution, commercial use or cloud processing rights.

## Data checks

The local snapshot at revision 2c68a9426afb5a9528b8f7c58091fb8a254ccbea has 330 entries, 327 unique usable recordings, 55 players, 185 beginner and 142 expert recordings. Three duplicate entries were excluded upstream. Zero missing or invalid recordings were reported. All split checks use seed 2026.

| Partition | Players | Beginner / expert recordings | Flat / open | Rows |
|---|---:|---:|---:|---:|
| Train | 37 | 126 / 96 | 111 / 111 | 222 |
| Validation | 9 | 30 / 24 | 27 / 27 | 54 |
| Reserved test | 9 | 29 / 22 | 25 / 26 | 51 |

Checks compare catalogue identities, original styles, SHA-256 identities, assignments, counts, ordered schema and labels. No player, recording ID, checksum or Git blob crosses partitions. Development reads test metadata and array headers only. Payload alignment with source NPZ files is checked on development rows and deferred until final evaluation for test rows. The fingerprint covers the manifest, plan, feature names, mapping and development X and y bytes. It does not hash sealed test feature values.

## Preprocessing

See [feature definitions](DATASET.md) and ml/courtlab_data/features.py. The original 44 columns cover duration, landmark validity, wrist, shoulder and hip positions, wrist motion and elbow, knee and torso angles. The main view drops duration_s and coverage, leaving 42. The all-column and two-condition views are sensitivity analyses only. Identity, labels, split, repetition, source and style never enter X. No oversampling is used.

Nonfinite numbers become NaN. Each fit learns per-column medians within its training rows. Logistic regression and SVC then standardise. Each candidate is independently refitted on all training players for validation. There is one missing left_displacement and six missing right_displacement values in training and three missing right_displacement values in validation.

## Predeclared comparison

All 37 training players contribute exactly six rows each. The splitter shuffles unique people within each category using NumPy seed 2026 and assigns them cyclically across five folds. This balances both participant and recording counts. Held-out fold class counts are 30/18, 24/24 and three sets of 24/18. Every fit and holdout contains both classes. Validation and test players are excluded from tuning.

| Family | Search |
|---|---|
| Dummy | Most frequent, movement view only |
| Logistic regression | C 0.1, 1, 10 and max_iter 3000 |
| SVC | Linear or RBF, C 0.1, 1, 10, gamma scale, no probability fitting |
| Random forest and extra trees | 200 or 400 trees, depth unlimited, 5 or 10, minimum leaf 2 or 4, sqrt features |

Each learned family tries uniform and balanced class weights. Searches run serially. Within families maximise mean fold macro F1, then balanced accuracy, weaker class recall and lower fold SD. The final comparison averages grouped CV and validation recording macro F1 equally. Within 0.01 of the best score prefer logistic, SVC, extra trees then forest in that fixed order. This is a simplicity preference, not a statistical significance claim. Timings are descriptive. Report whether both scores exceed the dummy. A failure means the candidate is unsuitable for integration. All models remain experimental.

Freeze the training-only fit to preserve the exact validated preprocessing and estimator. There is no train-plus-validation refit. A recording uses estimator.predict. Per person average expert probabilities or SVC decision margins, choosing expert at or above 0.5 or zero respectively. Model outputs are uncalibrated. No fallback class is supplied for unusable input.

Reports use true rows and predicted columns in beginner, expert order. Precision, recall and F1 arrays follow that order with zero for undefined ratios. ROC AUC and average precision use expert scores when both groups occur. For the selected fit, 1,000 bootstrap draws resample whole players with replacement. Discard one-class draws and report retained counts and percentile intervals for accuracy and macro F1. Nine people make uncertainty large and intervals unstable. Repeated recordings are dependent.

## Actual inspection and limitations

The analytic training-majority rule predicts beginner throughout. Fold macro F1 is 0.3618 (SD 0.0164). On validation it gets 30/54 recordings and 5/9 people correct, macro F1 0.3571 and balanced accuracy 0.5000. Matrices are [[30,0],[24,0]] and [[5,0],[4,0]]. This check needs no fitted estimator. At implementation time Windows blocked dependency installation with error 10013. Fitted comparisons, importances, export and final evaluation remain pending.

Median training duration is 4.333 s for beginners and 3.314 s for experts. Validation medians are 4.401 and 3.472 s. Valid landmark fractions are 94.68% and 95.40% in training, 95.08% and 96.90% in validation. All group median FPS values are 18. Movement timing may still encode clip length. Framing and site are unconfirmed. Group isolation reduces identity leakage but repeated movement patterns and camera conditions can confound results. Compare condition-only and full models, inspect style-specific errors and independently validate on different cameras and real play. Validation permutation rankings use 30 repeats and report mean and SD of the macro F1 decrease. Correlated features may share importance. Neither ranking nor fitted weights imply causation or coaching advice.

## Reproduction and artifacts

Follow [PowerShell setup and commands](../../ml/README.md#commit-12-offline-training). Inspect artifacts/training_reports/dataset.json, folds.json and majority_reference.json. Full training adds per-grid results, comparison.json, validation.md, selected.json and importance.json. Figures appear in artifacts/figures. The complete pipeline, metadata, validation predictions, model card, class mapping, schema and evaluation metrics go under artifacts/models. Verify reload predictions against validation before any further use. Only open trusted locally generated joblib files. The checksum detects damage and cannot authenticate a file supplied by someone else.

After review only, the explicit final command creates an exclusive test_started.json before loading held-out values. It saves test_result.json, updates export metadata and draws test figures. Repeating the command returns the stored result. A lock without results requires investigation. Do not clear it to rerun a consumed test. Keep the whole private artifact directory. No API integration or deployment is authorised by these results.
