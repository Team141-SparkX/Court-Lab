# Experimental forehand coaching

No professional tennis coach has independently validated these recommendations. The drills are practice ideas. Their repetition counts and all signal cutoffs are engineering choices without demonstrated coaching accuracy.

## Evidence and sources

- A. [USTA Net Generation High School Team Tennis Manual, The Forehand](https://www.usta.com/es/content/dam/usta/sections/southern/pdf/net-generation-high-school-team-tennis-manual.pdf#page=88) covers ready knees, take-back, acceleration through contact, comfortable extension and a range of finishes.
- B. [ITF Coaching and Sport Science Review 67](https://www.itf-academy.com/content/itf_download_file.php?file_itf=https%3A%2F%2Fd33so9os8hjs13.cloudfront.net%2Fitfcontents%2FCSSR+67+ENG.pdf#page=22) discusses rhythm and slow shadow practice.
- C. [Reid, Elliott and Crespo, 2013](https://www.jssm.org/jssm-12-225.xml-Fulltext) describes variations in forehand arm mechanics. See also [existing research R2 through R4](TECHNIQUE_EVALUATION.md) on stance-specific knee motion, timing and occlusion.
- D. [USTA Ready, Rally and Recover](https://www.usta.com/en/home/improve/tips-and-instruction/national/improve-your-tennis-game--court-positioning.html) motivates recovery practice. A clip ending after the swing cannot establish a missed return.

## Shared requirements for every row

Use one steady view with the playing side visible and movement visible across the image. Include both hips and shoulders for wrist motion, shoulder through wrist for elbow observations and both complete legs for knee observations. CourtLab cannot verify the viewing angle. All advice concerns the visible projection only. Movement along the lens axis can hide motion.

Use the existing evaluation of the selected hand. Require completed or partial status, a finite neutral finding, supporting frames, all named phase summaries, the existing visibility, phase, duration and coverage checks, at least six valid frames overall, full requested measurement coverage, zero interpolation and high combined reliability (at least 0.7). Reject finding warnings except partial timeline and contact proxy. Global warnings remain visible. Local evidence can survive gaps outside the phase. These are conservative display filters. Reliability combines phase quality, landmark quality, coverage, sample support and penalties. It is not a calibrated probability.

| ID and phase | Measurement and additional conditions | Interpretation and practice | Source |
| --- | --- | --- | --- |
| SW08 forward swing, strength | Every observed torso-relative wrist speed exceeds the detector cutoff and longest interior slowdown is zero | Continuous movement in view. Repeat the rhythm without a ball. Short pauses can escape detection. | A, B |
| SW08 forward swing, improvement | Longest interior slowdown lasts at least the configured stable interval and spans at least three samples. Withhold on abrupt peak warning or missing run metadata. | Replay a possible interruption. Only try a flowing swing if the pause is visible. Depth or intentional pace changes may explain it. | A, B |
| SW01 backswing | Net distance between early and late median wrist positions in torso lengths | Compare the turn into the forward swing across slow repetitions. No size target. | A, B |
| SW02 forward swing | Same displacement during the forward swing | Trace the hand into the swing. Distance alone gives no direction or pace grade. | A, B |
| SW06 follow-through and estimated contact | Same displacement from the end of the estimated contact window within follow-through | Compare comfortable finishes. No exact impact or finish-height claim. | A, C |
| UB02 forward swing | Signed elbow angle change between early and late samples in degrees. Use direction only outside the existing angle tolerance. | Compare relaxed arm shapes. Bent and straighter styles are possible. | C |
| LB01 preparation | Median bilateral knee flexion in degrees | Explore a comfortable ready position. No depth target. | A, C |

Both SW08 branches require a positive detector cutoff (20% of the phase's 90th percentile speed) and median speed above it. A run needs two active samples on each side. Duration spans first to last slow sample, with a default stable interval of 120 ms. A peak warning may still allow the strength when even the minimum clears the cutoff. These tests describe the image signal. They cannot establish a technical fault. Legacy evaluations lacking slow-frame counts cannot activate the improvement.

Select up to three cues, one per category. Rhythm comes first, then higher combined reliability (including phase reliability), then SW02 in a tie and stable ID order. The first linked drill's purpose supplies the focus. Use neutral review when no rhythm cue qualifies. If none qualify, give recording guidance. Remaining usable findings stay in technical details.

## Withheld interpretations

No calibrated view or suitable personal reference establishes low ready hands, excessive lean, stance width, unstable feet, unequal knee faults, backswing size, arm extension at actual impact or a required finish. Recovery phase presence cannot identify the tactical home position (D). Missing preparation or recovery produces filming advice only. No force, weight, 3D rotation, racket or ball measurement is inferred. THETIS group labels, predictions and similarity do not enter cue selection.
