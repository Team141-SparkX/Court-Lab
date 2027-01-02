# CourtLab | Reference Similarity Score

Commit 10 compares a single saved forehand evaluation with an explicitly selected reference distribution. Similarity describes proximity to that particular sample. It cannot establish technique quality, professional ability, accuracy, injury risk, certification or match performance. No real profile ships with the application.

## Architecture and persistence

The FastAPI router calls scoring_service, which reads the existing evaluation through evaluation_service.read_snapshot. This verifies the video UUID, hand, upstream fingerprints, evaluation algorithm and configuration. No video processing runs here. reference_profile_service scans a read-only local catalog. The pure technique_scoring package defines the registry, compatibility checks, per-metric calculation, aggregation and orchestration. The schemas separate stored profiles, whitelisted public metadata, score details and dashboard summaries.

REFERENCE_PROFILE_DIR defaults to backend/reference_profiles. Missing or empty directories are valid. Only direct JSON files are considered. A malformed catalog fails closed. Duplicate IDs and unsupported schema versions are conflicts. Synthetic profiles are skipped. Catalog files must be trusted and administered locally. Public IDs must be anonymous lowercase slugs. Public metadata omits free text, paths, provenance and samples. There are no catalog mutation endpoints.

SCORE_OUTPUT_DIR defaults to backend/outputs/scores. Each UUID has separate files per hand and SHA-256 of profile ID, with a separate unselected file. The latest run for a given hand and ID replaces the prior run, including when supplied recording conditions change. The declared request is stored. Generation serializes writers per video within the app process, closes a same-directory temporary file, checks input identities again and atomically replaces the target. Reads validate stored schema, counts, evaluation and profile byte fingerprints, measurement and phase identities, algorithm and registry versions, and policy hash. A failed write leaves the existing file intact. Multiple processes would require shared locking. Upstream video identity still depends on UUID and presence.

## Reference contract

Schema 1 accepts one forehand hand, camera, recording condition and optional style per profile. Use separate IDs for different strata. Profile version uses three numeric parts. Supported types are personal_baseline, research_dataset, coach_reviewed and synthetic_test. Review and validation are separate declarations. Validation is experimental, reviewed or validated. Neither is converted into a probability.

The following deliberately invalid template has placeholders, an invalid schema number and a test-only source. Do not install it. Each distribution represents one scalar per supported recording. Record the measurement resolution in the same unit and justify it in provenance.

```json
{
  "schema_version": 0, "profile_id": "<anonymous-slug>", "profile_version": "<major.minor.patch>",
  "name": "<private label>", "created_at": "<ISO timestamp with timezone>",
  "description": "<scope>", "stroke": "forehand", "handedness": "<left or right>",
  "camera": "<side, front, rear or oblique>", "conditions": "<fixed_full_body or fixed_upper_body>",
  "style": null, "source_type": "synthetic_test", "provenance": "<rights and cohort record>",
  "recording_count": null, "player_count": null, "coach_reviewed": false,
  "validation": "experimental", "evaluation_algorithm": "<verified version>",
  "phase_algorithm": "<verified version>", "measurement_algorithm": "<verified measurement contract>",
  "rule_registry": "<evaluation registry>", "normalisation": "<verified method>",
  "supported_rule_ids": ["<id>"], "limitations": ["<limits>"],
  "metrics": [{
    "rule_id": "<id>", "rule_version": "<definition version>", "metric": "<exact identifier>",
    "phases": ["<ordered support>"], "unit": "<unit>", "median": null, "q1": null, "q3": null,
    "mad": null, "lower": null, "upper": null, "resolution": null,
    "sample_count": null, "reliability": null, "method": "<median or interval>",
    "weight": null, "provenance": "<selection, resolution and interval justification>"
  }]
}
```

## Compatibility and registry 1.0.0

The player evaluation must match projected-motion-v1, the saved phase algorithm, evaluation registry 1.0 and the registered metric definition, unit, rule version and ordered phases. Current measurement records have no independent algorithm tag. The explicit compatibility label courtlab-measurement-schema-1 denotes the current schema 1 implementation only. It cannot distinguish changes made without a version bump. Require court-2d-torso-v1 normalisation, including the saved projected angles and torso-relative positions. See [the evaluation definitions](TECHNIQUE_EVALUATION.md).

Recording metadata comes from the caller. No camera inference is performed. Unknown or mismatched camera or condition blocks comparison. A specified flat or topspin style must match. Same-hand comparison only. Fixed upper-body footage cannot support lower-body rules. The system cannot verify declarations, camera geometry or intended shot. Reject time gaps, variable signals, unavailable observations, excess interpolation or insufficient support. Each excluded rule has a reason. No unavailable value is imputed.

Category weights allocate a fixed share to related observations. Each rule belongs to at most one category. Within-category registry weights are 1 for candidates and 0 otherwise. Reference weights from 0.5 through 1 limit relative influence to a twofold difference before reliability weighting. All choices are provisional.

| Category | Weight | Candidate rules |
|---|---:|---|
| LOWER_BODY | 0.20 | LB01 paired preparation flexion, LB03 change between phases |
| UPPER_BODY | 0.20 | UB01 backswing elbow median, UB02 forward elbow change |
| SWING_PROGRESSION | 0.25 | SW01 backswing displacement, SW02 forward displacement |
| FOLLOW_THROUGH | 0.20 | SW06 continuation after proxy window |
| MOVEMENT_STABILITY | 0.15 | LB05 hip-relative ankle excursion with identical phase support |

The stability label denotes comparison of projected foot movement only. Deliberate footwork can change the result.

| Descriptive rules | Reason |
|---|---|
| LB02 | Reuses flexion baselines |
| LB04, LB06 | Stance projection and intentional asymmetry |
| UB03 | Uncertain contact timing |
| UB04, UB05, UB06 | Screen inclination and camera-dependent tilts |
| SW03, SW04 | Speed tracking sensitivity and derivative noise |
| SW05 | Peak and contact proxy share the wrist signal |
| SW07 | Shares follow-through motion with SW06 |
| SW08 | Threshold-dependent duration |

## Mathematics

For measurement x and reference median m, retain signed difference x - m. Use d = abs(x - m) for median comparison. For an explicitly justified interval [L, U], use d = max(0, L - x, x - U). All values inside that interval match equally. The median describes a distribution and has no special coaching authority.

MAD is the median absolute deviation from the sample median. IQR = q3 - q1 using inclusive linear quartiles. Use scale = 1.4826 * MAD when supplied, otherwise scale = IQR / 1.349. The conversions approximate standard deviation for normally distributed values. Skew or mixed cohorts change their meaning. A supplied zero MAD is never replaced with IQR. Exclude scales below the documented resolution or floating-point spacing at the median. Reject non-finite intermediate differences. No epsilon denominator is added.

For z = d / scale, similarity = 100 * exp(-0.5 * z^2). At distances of zero, one, two and three scales the results are 100, 60.6531, 13.5335 and 1.1109. A narrow reference can therefore be very sensitive to noise. This is an experimental transformation. No eligible metric wraps around a circle. Displacement is already a magnitude. Signed flexion and elbow changes retain direction. Circular and sign-folding methods are deliberately unsupported.

## Reliability and coverage

SCORING_POLICY accepts a JSON object such as `{"min_samples":10,"min_categories":4}`. A weights override must include all five positive weights summing to one.

- Require at least five recordings per metric and two distinct players per profile, except for a personal baseline. Counts are support gates. Profile-wide diversity does not guarantee diversity for each metric.
- The minimum for evaluation, phase, measurement, measurement coverage and reference reliability is 0.40. The interpolation cap defaults to 0.20. Evaluation reliability already incorporates evidence penalties. Use r = min(evaluation reliability, reference reliability) once.
- For base weight b = registry weight times reference weight, effective weight = b times r. Category similarity = sum(similarity times effective weight) / sum(effective weight). Category reliability = sum(b times r) / sum(b) over scored metrics. An unreliable measurement cannot reduce similarity merely by multiplying its score.
- Category coverage = scored base weight / expected base weight across reference-supported candidate rules before filtering. An unsupported category has coverage zero. Overall weighted coverage = sum(configured category weight times category coverage) across all five categories. A small profile may cover only a subset of the registry. Read the counts alongside coverage.
- Display a category at 50% coverage and one metric by default. Display overall only with at least three displayed categories, four scored metrics within them and 60% of original weighted coverage contributed by displayed categories. Otherwise keep usable comparisons and return null overall. Overall similarity and reliability are separate means over displayed categories using their original category weights renormalised by the displayed weight sum. No second reliability multiplier is applied.
- Registered counts include descriptive rules. Reference-supported counts include the profile's declared distributions. Eligible metrics are those passing all checks including finite scale, and each is scored. Excluded counts cover every remaining registered rule. Partial results can retain comparisons without an overall number.

## HTTP usage

All routes use /api/v1. Swagger is available at /docs.

| Method | Path | Purpose |
|---|---|---|
| GET | /reference-profiles | List public entries |
| GET | /reference-profiles/{profile_id} | Read compatibility metadata |
| GET | /scoring/rules | Inspect registry, policy and method versions |
| POST | /videos/{video_id}/scores | Generate from saved evaluation |
| GET | /videos/{video_id}/scores | Retrieve complete result |
| GET | /videos/{video_id}/scores/summary | Retrieve dashboard counts and categories |

Example POST body for a future installed profile

```json
{"reference_profile_id":"profile-id","handedness":"right","camera":"side","conditions":"fixed_full_body"}
```

Use ?reference_profile_id=profile-id&handedness=right on retrieval. Omitting the ID selects the unselected result. No automatic default exists. An explicitly unknown ID returns 404. Invalid requests return 422, missing inputs 404, stale analysis, concurrent jobs and catalog conflicts 409, and corrupt files 500. A successful HTTP request may return reference_required, incompatible_reference, ambiguous, no_swing_detected, unsupported_analysis, insufficient_data, partial or completed. Only a complete source with all categories fully covered and displayed can yield completed.

## Verification

The existing authorised right-hand evaluation for 2a07999b-ef47-4c2f-bc3f-f8537d98b041 contained 17 neutral observations, two unavailable phases/rules and one insufficient-data result. The live application listed zero profiles. POST and both GET operations returned HTTP 200. Full retrieval matched generation. A missing named profile returned HTTP 404. The unselected result has no numeric assessment.

```json
{"status":"reference_required","overall_similarity":null,"overall_reliability":null,
 "weighted_coverage":0.0,"categories":[],"metric_results":[]}
```

### SYNTHETIC REFERENCE - ENGINEERING TEST ONLY

An isolated in-memory call to the pure scorer used tests/scoring_fixtures.py and the existing observations. Side view and fixed full-body framing were hypothetical test conditions. No camera facts were inferred. All reference statistics, support counts and reliability inputs in the fixture are invented. No synthetic output was persisted for this video.

| Category | Comparisons | Similarity | Coverage | Reliability |
|---|---|---:|---:|---:|
| Lower body | LB03 | 95.3120 | 0.50 | 0.6833 |
| Upper body | UB01, UB02 | 90.5093 | 1.00 | 0.7577 |
| Swing progression | SW01, SW02 | 82.2512 | 1.00 | 0.7600 |
| Follow-through | SW06 | 76.2028 | 1.00 | 0.4318 |
| Movement stability | None | null | 0.00 | null |

LB01 lacked preparation. LB05 carried a gap warning. The other 12 descriptive rules were excluded by design. Six of eight reference metrics remained. Weighted coverage = 0.20 * 0.5 + 0.20 + 0.25 + 0.20 = 0.75. The four displayed weights sum to 0.85. The partial engineering result was 85.8443 with reliability 0.6642. It has no player-quality interpretation.

For LB03 the observed change was 4.594338 degrees. The invented median was 0 and MAD was 10. Scale = 14.826, z approximately 0.3099 and similarity 95.3120. For an independent interval example with bounds [-2, 5] and scale 1, x = 4 has distance 0 and similarity 100. At x = 6 distance is 1 and similarity is 60.6531.

Historical milestone results (see [current verification](../../README.md#verification)). The full suite passed 385 tests including 316 prior tests. No real reference cohort was available for verification.

## Commit 11 prerequisites

Confirm license, consent, anonymisation, cohort suitability and intended use before collecting data. Preserve anonymous recording and player counts by metric. Separate hands, perspectives, shot styles and recording conditions. Document grip, intended shot and incoming ball height where possible. Review segmentation, occlusions, wrist proxy uncertainty and exclusions with qualified coaches. Record independent review decisions, repeatability-derived resolutions, distribution assumptions and limitations. Freeze measurement algorithm identifiers before reference generation. Test on held-out players and examine sensitivity, missingness and subgroup coverage before validating weights or display thresholds.

[Reid, Elliott and Crespo (2013)](https://www.jssm.org/jssm-12-225.xml-Fulltext), the [ICCV Workshops 2025 paper supplied in the brief](https://openaccess.thecvf.com/content/ICCV2025W/AMFG/papers/Wang_Generating_Tennis_Action_Instruction_Based_on_a_Large_Language_Model_ICCVW_2025_paper.pdf) and [THETIS](https://github.com/THETIS-dataset/dataset) are background or future review leads only. No dataset was downloaded. These links provide no validation claim for the formula, weights or thresholds. Camera projection, different effective forehand styles and the absence of measured impact, racket position, physical ball and racket speeds or true 3D rotation limit interpretation.
