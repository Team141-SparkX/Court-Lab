# CourtLab MVP backend

Follow [setup](../../backend/README.md) and the [React integration contract](FRONTEND_API_GUIDE.md). The MVP expects one player, one intended forehand and explicit anatomical handedness.

A synchronous FastAPI background task runs off the event loop after the 202 response. It validates the MP4, processes every frame with MediaPipe, renders a silent H.264 overlay, calculates the 19 projected measurements, detects phases and runs the 20 descriptive rules. Optional classification and deterministic feedback feed one result. Existing individual routes remain available. Avoid running manual analysis writes during the automated workflow.

Use one Uvicorn process. The pose semaphore bounds concurrent processing. Admission allows two extra waiting jobs. The active video set prevents duplicate submissions. Atomic JSON under outputs/analysis stores progress and the latest aggregate. Polling identifies abandoned jobs after restart. Request analysis again to retry. Cache checks include file sizes and modification times, settings, hand and classifier identity. Changing hands reuses compatible poses and overlay. Keep uploads immutable. The cache is for local operation and cannot detect deliberate same-size edits with preserved timestamps.

Feedback uses only neutral observations with supporting frames, reliability at least 0.4 and the configured evaluation coverage floor. Variable signals and time gaps are withheld. Highest reliability wins within each category, with rule ID breaking ties. Up to three distinct categories link to seven optional activities. Missing phases produce recording advice. No ball or racket is detected. Reference comparison remains a separate explicit scores request with compatible metadata. No real profile was available. The dashboard returns reference_required and null similarity.

The optional [THETIS experiment](MODEL_TRAINING.md) uses the original 44-feature formulas, verified 32-frame representation and a trusted checksum-pinned local linear SVC. The exported pipeline selects 42 features, imputes and scales. The backend requires full-frame sampling, compatible measurement settings, a supported swing, at least five frames, 60% pose and resampled landmark coverage and 34 finite movement features. These are engineering safeguards. Results describe participant group resemblance only. Historical recording accuracy was 60.78%, macro F1 59.52%, and participant accuracy 66.67% across nine held-out people. No new test evaluation was run. Distribution and deployment permissions remain unverified.

## Personalised coaching

The feedback service ranks eligible neutral findings independently of inference and scoring. See [coaching rules](COACHING_RULES.md) for sources, gates and limitations.
