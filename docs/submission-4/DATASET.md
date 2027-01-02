# CourtLab | THETIS acquisition and preprocessing

Commit 11 provides a local RGB research pilot, two future classifier representations and a separate experimental reference path. See the [offline workspace](../../ml/README.md) for exact PowerShell commands, private review placeholders, artifact paths and Colab preparation.

## Source and rights

The [official THETIS repository](https://github.com/THETIS-dataset/dataset/tree/2c68a9426afb5a9528b8f7c58091fb8a254ccbea) requests citation of one of its listed papers. Cite Sofia Gourgari, Georgios Goudelis, Konstantinos Karpouzis and Stefanos Kollias (2013), [THETIS: Three Dimensional Tennis Shots a Human Action Dataset](https://www.cv-foundation.org/openaccess/content_cvpr_workshops_2013/W08/papers/Gourgari_THETIS_Three_Dimensional_2013_CVPR_paper.pdf), IEEE CVPR Workshops, pp. 676-681.

The original abstract states availability for research. The GitHub metadata reported a null license, with no separate license file in the inspected root. A public URL and citation request do not settle the following permissions.

| Use | Evidence and remaining review |
|---|---|
| Local research pilot | Supported by the paper's research-purpose statement. Keep recordings private and cite the source. |
| Training | No explicit separate ML or commercial model terms verified. Confirm scope before training, cloud transfer or releasing weights. |
| Derived statistics and profiles | No explicit publication permission verified. Keep private and confirm anonymisation and release rights before distribution. |
| Original AVI, frames and overlays | Redistribution rights unverified. Exclude from Git, presentations and public storage pending clearance. |

The original paper describes two indoor sites, a stationary Kinect approximately 1.6 m high, varying backgrounds and some view variation. It reports 31 amateurs and 24 experienced players. The repository README assigns p1-p31 to beginners and p32-p55 to experts. These are group labels, without individual technique grading. [Mora et al. (2017), Deep Learning for Domain-Specific Action Recognition in Tennis](https://openaccess.thecvf.com/content_cvpr_2017_workshops/w2/papers/Mora_Deep_Learning_for_CVPR_2017_paper.pdf#page=3) describes physical rackets and no ball in THETIS. This was checked through indexed paper text. No downloaded clip was visually assessed. There is no confirmed contact event or universal camera perspective.

## Verified directory metadata

The [RGB tree](https://github.com/THETIS-dataset/dataset/tree/2c68a9426afb5a9528b8f7c58091fb8a254ccbea/VIDEO_RGB) has twelve action directories. The repository also contains VIDEO_Depth, VIDEO_Mask, VIDEO_Skelet2D and VIDEO_Skelet3D. The legacy pilot indexed six RGB directories. Only the first two are active. File names encode actor, action and repetition. The following examples were observed in Git tree metadata.

| VIDEO_RGB directory | Original filename | Pilot grouping |
|---|---|---|
| forehand_flat | p32_foreflat_s1.avi | forehand |
| forehand_openstands | p32_foreopen_s1.avi | forehand |
| backhand | p32_backhand_s1.avi | backhand |
| backhand2hands | p1_backhand2h_s1.avi | backhand |
| flat_service | p10_serflat_s1.avi | serve |
| smash | p10_smash_s1.avi | smash |

Pinned revision 2c68a9426afb5a9528b8f7c58091fb8a254ccbea. Each directory contained 165 entries from 55 actors with s1 through s3. Across these six directories 990 entries accounted for 2,009,584,020 bytes and 984 unique Git blobs. Six identical s2/s3 pairs occurred within the same actor and action. They were p47 backhand, p55 backhand2h, p55 serflat, p13 foreflat, p55 foreflat and p55 foreopen. The default pilot uses s1 only. File sizes from 651,084 to 6,066,022 bytes are inconsistent with ordinary Git LFS pointer files. Only local recordings have undergone byte and decode checks. The downloader checks for pointers, Git blob identity and exact size and computes SHA-256 locally.

## Commit 11B forehand-only MVP

The 24-file pilot subsequently completed locally with 24 accepted recordings. Its eight non-forehands remain untouched. The active snapshot contains only foreflat and foreopen, 165 each across 55 people, with 186 beginner and 144 expert entries totalling 652,762,954 bytes. Retaining the first filename per Git blob leaves 327 distinct recordings (185 beginner, 142 expert, 647,245,470 bytes). Conflicting identities fail selection. The local run verified 16 forehands and left 311 files totalling 622,994,892 bytes pending. See the [PowerShell workflow](../../ml/README.md#commit-11b-forehands).

The future Random Forest target is participant group (0 beginner, 1 expert). Neither the predicted group nor the original style is a technique grade. Automatic stroke recognition is outside the MVP. Keep style and all identity, source, repetition, partition and target information outside X. Compare training-only feature subsets for sensitivity to duration, valid fraction, FPS and tracking conditions. FPS and visibility are diagnostic metadata. Fit preprocessing on training participants only. Report validation results before evaluating once on unseen test players.

Seed 2026 shuffles free participants within each expertise stratum and fills remaining quotas after honouring the pilot reservations. Each stratum rounds 15% per holdout and assigns the remainder to training. Every derived row inherits the source partition. Both styles and both categories must occur in each partition. The full plan has zero participant and blob overlap.

| Planned split | Beginners | Experts | Flat | Open | Unique recordings |
|---|---:|---:|---:|---:|---:|
| Training | 21 | 16 | 111 | 111 | 222 |
| Validation | 5 | 4 | 27 | 27 | 54 |
| Test | 5 | 4 | 25 | 26 | 51 |

Local arrays have 12/2/2 rows. Both local holdouts lack beginners. All 12 training clips had detected poses on every frame, with a median 4.75% invalid landmark fraction and 17-18 FPS. No training feature was constant or non-finite. These are partial diagnostics.

Hand estimation compares torso-normalised wrist excursions, median wrist and elbow speeds and sustained activity on consecutive jointly visible frames. It abstains for gaps, weak motion or ambiguous differences. Reliability scales movement contrast by paired tracking coverage and is uncalibrated. Mirroring, occlusion and the supporting arm can reverse estimates. Only checksum-bound, evidenced manual confirmation can qualify a hand for profiles. Unknown hands remain eligible for classification.

No compatible training group could be formed. Supply independent recording reviews, confirmed hand, view and framing, reliable phase measurements and evidence of positive resolution in each rule's units. The report separates recording exclusions from per-style metric prerequisites. Only eligible training experts contribute, with no validation or test scoring in this mode.

## Processing contracts

1. Validate canonical filenames and labels, actor range, repeat index and official file metadata. Use OpenCV to read every AVI frame, checking positive metadata, resolution, aspect ratio, duration, codec and decoded frame count. Reject duplicates by SHA-256. This does not detect every possible re-encoding or near duplicate. Public upload restrictions are unchanged.
2. Legacy pilot only. Freeze participant groups before analysis. A fixed seed searches 300 group assignments for class presence and then closeness to the target 70/15/15 recording proportions. Rounded participant counts and at least one participant per holdout take precedence. The pilot is exploratory even with all classes present. Below three participants no split is made. Missing classes, group counts and overlap checks are reported. The assignment file prevents silent repartitioning.
3. Run the existing MediaPipe VIDEO processor at step one. Each frame retains its source index, millisecond timestamp, detected flag, 33 named landmarks where present, x/y/z, visibility and presence. Time uses source index divided by average FPS and may be approximate for variable-rate footage. MediaPipe z is a model output with no claim of metric depth. Cache identity includes the recording and model hashes. Only one raw recording is processed at a time.
4. Convert each x/y pair to (x times width, y times height). Normalised xy = (point minus hip midpoint) / distance between shoulder and hip midpoints. Require reliable anchors and the backend minimum separation. Point confidence is the lesser of visibility and available presence. Insufficient confidence, missing anchors and out-of-view coordinates invalidate points.
5. Preserve original samples. Interpolate linearly at 32 uniformly spaced timestamps including endpoints, only between valid samples separated by at most 150 ms. Never extrapolate or pad with valid-looking zeros. Invalid coordinates are NaN with a false mask. The interpolation flag distinguishes reconstructed samples and confidence uses the weaker endpoint. Default stacked xy shape is N x 32 x 33 x 2. Confidence, validity and interpolation arrays are N x 32 x 33.
6. The phase-independent 44-feature vector includes duration and valid fraction, 18 wrist/shoulder/hip coordinate summaries (p90 minus p10 on both axes and median relative height), eight bilateral wrist descriptors (endpoint distance, median and p90 consecutive speed, peak end-time fraction), signed median wrist speed difference and 15 elbow, knee and inclination percentiles. Speeds use elapsed seconds, excluding long gaps. Missing descriptors are masked. Raw classifier inputs never include player ID, recording identity, source, label, expertise or split. No transformations were fitted.
7. Only reviewed training experts with original forehand labels can contribute reference values. Confirm the playing hand, camera and condition against each checksum. Keep foreflat and foreopen separate. Reuse the backend measurement, phase, evaluation and scoring rules. Same-run processing uses one algorithm stack. Reject weak measurements with the existing scoring gates. Where phase support differs, use the subset with most distinct players, then most recordings, and report omitted support.
8. Aggregate repeated measurements to a median per player before the population median, inclusive quartiles, IQR and MAD. Store per-metric sample size, player count, median coverage and reliability in the report. Require the existing minimum support (default five recordings and two people), trustworthy unit-specific resolution evidence and usable dispersion. Profiles remain research_dataset, experimental and coach_reviewed=false. No thresholds are relaxed. A usable distribution does not guarantee sufficient overall score coverage.
9. Validate the schema, measurement contract, phase and evaluation versions, unit, hand, view, support and mathematical comparison with Commit 10. Training comparisons check eligibility only. In legacy pilot mode use matching validation participants for exploratory distributions and report withheld comparisons. Never score the reserved test participants. Nothing is installed in the production catalog.

## Verification and Commit 12

Historical milestone results (see [current verification](../../README.md#verification)). The backend passed all 385 tests before and after the change. The offline suite passed 35 tests. Synthetic verification covered 14/3/3 participant groups for 20 generated identities, AVI decoding, failures, missing data, balanced distributions, isolated reference contracts and withheld scores. A separate temporary eight-frame 256 x 192 MJPG AVI at 25 FPS exercised the actual pose model and cache. As expected for a blank clip, zero poses were detected, all resampled coordinates were masked and 44 feature slots were produced. These numbers are unrelated to the real dataset.

Before training, complete acquisition, verify arrays, review near duplicates and conditions, confirm rights and validate preprocessing compatibility. Keep private outputs outside Git and production.
