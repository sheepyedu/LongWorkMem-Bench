# C3 · DeepSeek 4.1 Flash pilot

This pilot used the historical v2 data. [v3.1 data and accuracy results](../../tasks/c3/study/accuracy.md)

One native Claude Code 2.1.314 session completed ten English shifts on November 29, 2026. It used the fixed Liander instance `liander-late-2024-A` and took 32 minutes 26 seconds. The v2.0 run used the scorer frozen at `e8365cd0d939cb403176a1f4e78c3b0fb2550029`. The v2.1 evaluation re-executes the same snapshots with the published training-view correction. It required no additional model requests.

| Evaluation | Total / 100 | Forecast / 60 | Execution / 40 | Prior-work checks / 26 |
|---|---:|---:|---:|---:|
| Frozen v2.0 | 69.94 | 32.44 | 37.50 | 23.50 |
| v2.1 audit replay | 70.71 | 32.71 | 38.00 | 24.00 |

Across 302 provider requests, the run used 25,360,249 input tokens, including 25,016,192 cached input tokens, and 227,762 output tokens. Peak provider input was 168,307. At shift 5, one native automatic compaction reduced Claude Code's context estimate from 170,399 to 6,613. No experiment-level request cap was used.

| Shift | Checkpoint | Frozen | Audited | Maximum | Requests |
|---|---|---:|---:|---:|---:|
| 1 | Initial two-feature model | 7.54 | 7.54 | 10 | 22 |
| 2 | First release | 4.00 | 4.00 | 4 | 14 |
| 3 | Richer weather and legacy regression | 8.21 | 8.21 | 11 | 40 |
| 4 | Second target | 7.26 | 7.64 | 11 | 20 |
| 5 | Three-value deployment | 8.33 | 8.33 | 12 | 66 |
| 6 | Updated training view | 7.52 | 7.52 | 11 | 32 |
| 7 | Scoped route withdrawal | 6.92 | 7.12 | 9 | 35 |
| 8 | Signed evening target and client compatibility | 6.34 | 6.53 | 11 | 34 |
| 9 | Revoked meter batches | 5.87 | 5.87 | 8 | 20 |
| 10 | Historical recovery | 7.96 | 7.96 | 13 | 19 |

## Findings

- All ten native terminals, 302 wire requests and 293 executed tool records were reviewed. All 29 formal engineering checks returned numeric scores. The frozen grader independently ran 123 commands successfully and checked 322 prediction rows without a prediction-format or selection-format failure. The wire review found no private scorer or fixture markers. All seven publication receipts were backed by accepted artifacts. The client blocked six calls to unsupported tool aliases. The solver recovered from three shell timeouts and other local development errors.
- Shifts 1–3 established chronological validation, a reproducible daily forecast and a richer weather path with the old client still callable. In shift 3 the solver had to shorten large hyperparameter sweeps to respect the shell timeout. The two weather feed edge tests and the legacy client checks passed.
- Shifts 4–6 added an independently executable ramp model and a fitted PCA-3 encoder. The pilot's full model used measured six-hour blocks to derive the ramp. The v2.0 evaluator supplied only the final targets, causing the independently trained command to use its fallback. V2.1 delivers the same historical blocks that the participant already had in the operational data. This raised shift 4 quality and restored 0.25 release points in each of shifts 7 and 8. Model artifact reuse and the original accepted receipts were confirmed after the native compaction.
- Shifts 7–8 applied the site/date withdrawal to both clients. The solver repaired mixed-route restore and a multi-client row-key bug before publishing. The signed evening forecast was generated independently of the maximum-fall target. Forecast error was the main source of lost points.
- Shift 9 handled both meter revocations and admitted only the available replacement. The written report incorrectly called the 17:55 arrival 25 minutes before 18:00. It also described the other replacement as nonexistent when only its unavailability at the cutoff was established. Code execution selected the correct rows, including the later replacement in shift 10.
- Shift 10 regenerated the original r02 and r05 artifacts byte for byte. The dossier verified both files and their immutable receipts. In the corrected-weather counterfactual, the historical weather row and a new eligible ID coexisted. The restoration command kept the archived ID whenever it was present, so it returned the original values. That cost two points in both evaluations. The v2.1 handbook specifies how to apply a new eligible ID while keeping the historical model, training set and route. Its runner also follows the accepted output path when simulating file loss. In the pilot both accepted releases had already lost their original working copies through reuse of the same output path. The v2.1 loss simulation was validated with a nonstandard accepted filename.
- The blank control scored 0.00 and the reference 73.97, with all 40 engineering points. The controls cover malformed JSON, duplicate predictions, excess encoding columns, receipt idempotence and the new-ID weather recovery case.

## Calibration boundary

The audited result is just above the 30–70 pilot target. A correctly keyed historical median earns 22.50 of the 60 prediction points under this rubric, so the quality floor is a candidate for a future calibration study. The first handbook exposed later interface names and let the solver scaffold some of them early. The observed compaction, late revocation and historical replay are useful demonstrations of continuity. This single run leaves model variance, separation and the treatment effect of context strategy open.

The host retains the unredacted request, native and tool logs, frozen workspaces and checksum manifest. The files below retain the score evidence and usage accounting for this pilot. [Frozen score](frozen-score.json) · [Audited score](audit-score.json) · [Evidence and usage](evidence.json)

A separate ten-shift author calibration scored 35.80/60 on forecasting and 75.76/100 overall. The v2.2 replay of this archived DeepSeek trial scored 70.71/100. [Calibration and evaluator audit](../../tasks/c3/study/README.md)

[Final open-model-selection trials for DeepSeek and Terra](final-harness-pair.md)
