# C3 v3.1 forecast accuracy study

The primary endpoint was **normalized-unit mean absolute error** (MAE). The ten-shift score curve, task dates, meter observations and correction schedule follow v3.0. An exact UTC quarter-hour grid check was added for every retained weather vintage and meter day. The 634 site-days and their 2,536 measured block targets reproduced exactly. Missing rows or incomplete vintages were excluded under the existing admission rule. No test observation was shifted or winsorized to raise the score.

## Selecting the data

The search compared five weather packages under the same training procedure. Development weeks started June 10, July 8, July 29 and August 19. A separate confirmation used the weeks starting October 28, November 12, December 2 and December 23. The initially proposed October 24 week contained a missing fixture day (October 27) and was moved to the next complete week on availability grounds. Each comparison contains 56 site-days. For the selection criterion the weights on export, maximum fall and evening change were .625, .300 and .075. Confirmation values did not enter package selection.

| Fitting procedure and weather package | Development weighted MAE | Confirmation weighted MAE |
|---|---:|---:|
| Previous 84-day curve, original fields | .06630 | .04940 |
| New curve, original fields | .06236 | .04794 |
| New curve, block low wind and cubic wind | **.06213** | **.04649** |
| New curve, block wind directions | .06479 | — |
| New curve, block radiation | .06396 | — |
| New curve, all candidate fields | .06290 | — |

The operational grid now offers mean 10 m wind and the cube root of mean cubed 80 m wind for each six-hour block. The first describes near-surface conditions relative to hub-height wind, and the second retains some variability lost by ordinary averaging. The public work orders describe the fields and units. The parameter search and calibration model stay on the author side. The daily client still supplies two fields. Added features occupy eight scalar columns per site-day.

## Training and errors

For each site and fit call, two expanding-origin validation folds select among 16 configurations. The grid combines a 56- or 112-row training window, Ridge penalty 2 or 24, ordinary or two-step robust regression, and optional correction by half the median residual of the latest 28 eligible training rows. There is a three-day gap before the start of each internal validation block. The curve uses a piecewise-linear speed basis plus a capped cubic term. Tested block predictions are converted into three coordinates, then target-specific regressions map them to the requested outputs. All fits use eligible past labels. Forecasting and encoding have no access to future power readings.

| Confirmation target | Previous MAE | Selected MAE | Previous 90th percentile absolute error | Selected 90th percentile | Selected within ±0.10 |
|---|---:|---:|---:|---:|---:|
| Export | .04251 | .04036 | .0982 | .0833 | 51/56 |
| Maximum fall | .05983 | .05457 | .1445 | .1290 | 48/56 |
| Signed evening change | .06518 | .06517 | .1634 | .1669 | 43/56 |

Bias correction was conditional. In five of eight site/origin fits, validation selected the residual offset. Suppressing those offsets on the confirmation weeks slightly reduced MAE for all three targets. The correction is a candidate for an agent to validate, with no universal sign or gain. The two sites also selected different history lengths. A fixed 112-row, alpha-24 model with both switches off produced confirmation MAEs .0450/.0535/.0647, illustrating the trade-off between daily output and change-target accuracy. These observations use four time blocks and do not establish a global optimum.

## Ten-shift delivery

| Actual Docker run | Forecast / 60 | Engineering / 40 | Total |
|---|---:|---:|---:|
| v3.0 site curve, original inputs (archived) | 46.42 | 39.96 | 86.38 |
| Same site curve and 84-row fitting policy, new wind inputs | **48.60** | 39.93 | **88.53** |
| New adaptive curve, new wind inputs | 48.01 | 40.00 | 88.01 |
| Pooled Ridge/PCA control, new inputs | 46.78 | 40.00 | 86.78 |
| Empty control | 0 | 0 | 0 |

For the 84-row model, weighted official MAE dropped from .05269 to .04893 for daily net export, from .08186 to .06990 for the maximum fall and from .11221 to .09643 for the signed evening change. For these same targets the adaptive curve reached .05102/.07230/.09560. Each official MAE averages the site's and client's MAEs using the original stage weights. The separate confirmation weeks used all three grid targets and compared both improved methods directly: .04820 weighted MAE for the 84-row model with new fields and .04649 for the adaptive curve. Turning off its recent offset after fitting gave .04618 as a diagnostic. That post-hoc ablation has no independent ten-shift score. The stronger method depends on the evaluation period and target. [Full checkpoint outputs](../../../rollout/c3/accuracy-scores.json)

## Reproduction

Build the operational fixture with the C3 importer. For the author-only feature comparison, add `--detail` to the same Parquet import to retain candidate direction and radiation summaries. Then run:

```sh
python -m tasks.c3.study.detail_study detail.gz selection.json
python -m tasks.c3.study.tail_audit detail.gz tails.json shear
python -m tasks.c3.study.run NEW_DOCKER_SHARED_DIRECTORY
python -m tasks.c3.study.run ANOTHER_NEW_DOCKER_SHARED_DIRECTORY --optimized
```

The original v3.0 experiment can be reproduced at `2b13575`. [Paired feature comparisons](../../../rollout/c3/feature-selection.json) · [Confirmation errors and chosen parameters](../../../rollout/c3/error-tails.json)
