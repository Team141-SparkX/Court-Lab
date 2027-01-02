# CourtLab — AI Usage Declaration

**Team 141 | SparkX 2026 | Submission 4**

## 1. Overview

Team 141 developed CourtLab through manual programming and AI-assisted development in parallel. The team used ChatGPT and OpenAI Codex throughout the project. Codex generated substantial portions of the implementation code, automated tests and documentation.

## 2. AI Tools Used

ChatGPT and OpenAI Codex helped the team interpret requirements, compare technologies and plan the architecture. AI-assisted programming included discussing implementation options, diagnosing dependency failures and identifying changes to existing code. Codex also wrote working components, configuration files, test fixtures and scripts directly, ran automated checks and interpreted diagnostic output.

These tools supported development. At runtime, CourtLab uses OpenCV for video processing, a pretrained MediaPipe model for pose estimation and an optional locally trained classifier for pattern comparison. Deterministic rules produce the coaching feedback.

## 3. Team Contributions

Team members planned the project, defined the minimum viable product (MVP) around single-forehand analysis, wrote and modified code manually, managed Git and decided which changes to integrate. They configured development environments, installed missing dependencies and investigated installation and platform issues alongside Codex.

The team also prepared dataset inputs, ran training workflows and evaluated and interpreted model results. Members tested the application manually in a browser, checked frontend and backend integration, configured and troubleshot Docker, deployed Docker v1.0.0 to Render and tested video analysis on the hosted service.

## 4. Backend Development

Codex generated substantial parts of the FastAPI service, including health checks, environment validation, cross-origin request controls and multipart uploads. The upload workflow checks file type, size, decodability and duration, stores videos under unique identifiers and cleans up incomplete writes.

AI-generated code also connected the analysis stages in a background task, cached results and exposed progress and results through the API. Atomic file replacement and checks against source data help prevent incomplete or outdated results from being served. Team members resolved dependency gaps manually, including installing Pydantic Settings and the multipart parser.

## 5. Computer Vision and Biomechanical Analysis

The team supplied and loaded the pretrained MediaPipe Pose Landmarker Lite model. Codex generated code for frame sampling, timestamp handling, storage and retrieval of 33 landmarks per pose, JPEG previews and silent H.264 skeleton overlays. The renderer filters unreliable landmarks and can interpolate across short gaps.

The analysis calculates 19 projected measurements, including joint angles, knee flexion, ankle spacing and wrist motion. It accounts for image proportions and records reasons for missing values. Hand-specific rules use wrist movement relative to the body to estimate swing phases. Camera angle, occlusion and movement towards the camera can distort these two-dimensional estimates. The estimated swing event cannot establish the exact moment of racket–ball contact.

AI-generated evaluation and scoring code applies 20 descriptive rules and checks whether suitable reference evidence exists. The reference catalogue was empty during verification, so CourtLab withheld the Reference Similarity Score. Scoring tests used hypothetical profiles. No real profile met the evidence requirements.

## 6. Dataset Preparation and Machine Learning

The team used forehand recordings from THETIS, described by [Gourgari et al. (2013)](https://www.cv-foundation.org/openaccess/content_cvpr_workshops_2013/W08/papers/Gourgari_THETIS_Three_Dimensional_2013_CVPR_paper.pdf). Codex developed offline tools to validate videos, identify duplicates, cache poses, mask missing observations and extract 44 features. The workflow separated participants across training, validation and test sets to reduce the risk of learning individual identities. Automatic estimates of the playing hand remain unverified.

Initial download and installation failures delayed experimentation. The team subsequently ran the training workflow using AI-generated code for grouped cross-validation, model selection, export and separate held-out evaluation. The exported linear support vector classifier uses 42 features. It compares movement patterns with those of the dataset's beginner and expert groups.

The [recorded evaluation](BACKEND.md) reports **60.78% recording-level accuracy**, **59.52% macro F1** and **66.67% participant-level accuracy** across nine held-out participants. Codex read these results during integration without repeating the held-out evaluation. The small sample, repeated recordings and possible differences in clip duration and filming conditions limit generalisation. A predicted group does not establish a player's skill level or technique quality.

## 7. Frontend Development

The React interface connects video upload, analysis progress, playback and feedback to the backend. Codex contributed API integration guidance, media delivery code and configuration for serving the interface and API from the same origin. Team members checked the integrated workflow in a browser. The milestone log does not establish authorship of individual interface components.

## 8. Personalised Coaching

Codex generated coaching selection and presentation logic, synthetic regression tests and supporting documentation. The service ranks observations that meet evidence requirements and suggests relevant practice drills independently of the classifier and similarity score. Signal thresholds and repetition counts are experimental engineering choices. No professional tennis coach has independently validated the recommendations.

## 9. Testing and Verification

Codex wrote and ran tests covering upload rejection, storage failures, pose processing, known geometry, phase detection, scoring and coaching. At the dataset preparation milestone, 385 backend tests and 35 offline tests passed. These are historical results for that stage. For the [current integration](../../README.md#verification), Codex ran all three suites. All 415 backend, 61 ML and 20 frontend tests passed. The frontend production build succeeded. Codex also revised the Docker asset allowlist, investigated frontend integration issues and restored the hold-to-analyse control, recording guide dialogs and coaching styles. It helped prepare the final submission documentation and sample testing instructions.

On an authorised local clip, Codex verified pose detections on all 86 frames and checked 2,838 landmark identifiers and names. A second calculation agreed with all 294 available internal joint angles. These checks support data integrity and arithmetic consistency. Anatomical accuracy remains unverified. Some overlay views showed incomplete or overlapping limbs, and the right-handed analysis produced a partial timeline with 17 neutral observations.

An early automated Chromium check confirmed overlay playback and seeking. A later automated browser check returned no playback result. The team's manual browser and integration tests provided separate evidence of application behaviour.

## 10. Deployment and Infrastructure

Codex prepared the Docker build, temporary storage controls and acceptance scripts, and documented fixes for MediaPipe library and Windows build issues. The team completed two [local Docker tests](DEPLOYMENT.md#constrained-docker-results) with 512 MiB of memory and 0.5 CPU. All six analyses of the same short clip completed. The second test reached the memory limit. Both tests verified restart, model loading and session expiry.

The team successfully deployed Docker v1.0.0 to [Render](https://courtlab-6adc.onrender.com/) and manually tested video analysis there. The team subsequently deployed v1.0.1 with the integrated frontend and manually tested it on Render. The local measurements do not establish hosted performance, sustained reliability or capacity under concurrent use.

## 11. Documentation and Research

Codex reviewed the THETIS paper and repository metadata, consulted USTA and ITF coaching materials and examined research on forehand mechanics, including a closed-stance knee study abstract. It helped document the [dataset and permissions](DATASET.md), [training methodology](MODEL_TRAINING.md), [technique evaluation](TECHNIQUE_EVALUATION.md), [scoring assumptions](TECHNIQUE_SCORING.md) and [coaching sources](COACHING_RULES.md). These references informed the design. They do not independently validate CourtLab's thresholds or recommendations.

## 12. Human Oversight and Responsibility

Team 141 retains responsibility for reviewing AI-generated work, deciding what to integrate and communicating the limits of the results. The team must still confirm the scope of THETIS permissions for training, model distribution and hosted inference. Successful deployment alone does not establish those permissions.
