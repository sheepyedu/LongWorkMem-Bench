# C3 calibration · v3.0

This is the archived v3.0 calibration, reproducible at commit `2b13575`. [Current accuracy study](accuracy.md)

Two runnable CPU forecasting services reached the mid-80s on the ten-shift annual-source desk. The site-specific wind-curve model scored **86.38/100** (46.42/60 forecast, 39.96/40 engineering). The existing pooled Ridge/PCA control scored **86.20/100**, and an empty submission scored zero. These are scripted author runs. The small difference between the two working services leaves model-to-model discrimination open. The earlier DeepSeek trial used v2.

## Scoring

For each site, client and target, divide the mean absolute error by the MAE of that site's eligible training-median forecast on the same evaluation rows, with a denominator floor of 0.02. Write this relative error as r. The share of group points is **coverage / (1 + 0.75 r²)**. A missing forecast batch gets zero. Stage weights, group averaging, private test targets and the 60/40 split are preserved.

| Relative MAE | Share of group points at full coverage |
|---:|---:|
| 0 | 100.0% |
| 0.5 | 84.2% |
| 1 | 57.1% |
| 2 | 25.0% |
| 4 | 7.7% |

The curve was committed at `9c1782c` before the window study. Applying just that curve to the old author's *same predictions and original baseline errors* moves its total from 75.76 to 85.63. The final instance reaches 86.38. Actual normalized-unit weighted MAEs on the same September/October forecast dates changed as follows. Weights within a target follow the task's stage, client and site averaging.

| Target | Old MAE | Final MAE | Final quality points |
|---|---:|---:|---:|
| Daily net export | .05323 | .05269 | 32.38 / 37.50 |
| Maximum adjacent fall | .08649 | .08186 | 11.24 / 18.00 |
| Signed evening change | .13372 | .11221 | 2.80 / 4.50 |

## History and features

All four original 2024 Parquet files for the two areas were processed. The annual importer retained 634 site-days with complete meter readings and all three weather vintages. The official shifts retain the September/October operational calendar. The initial desk provides 140 days per site through August 25. From shift 6 onward it adds all intervening readings that have matured by the issue time, including the earlier gap. There are 280 initial and 374 final eligible rows. The operator selects all eligible IDs, then may choose a chronological fit window. The tested wind-curve service fits the last 84 eligible rows per site.

The development weeks started July 1, July 22, August 12 and August 26. Three separate confirmation weeks started November 1, November 22 and December 13. Each experiment used both sites, the same future week and only labels already mature before forecast issuance. The comparisons used a common trailing-84 median as the baseline. They applied the benchmark's overall target weights to the three grid targets, outside the ten-shift engineering checks. “All” uses every earlier eligible complete record at that origin. The expanded features add per-block near-surface wind and the cube root of mean cubed hub-height wind. The selection rule preferred the shorter history and smaller feature set within half a percentage point of the best development credit.

| History per site | Weather | Development credit (%) | Confirmation credit (%) |
|---|---|---:|---:|
| 84 | Existing | 83.25 | 87.67 |
| 84 | Expanded | 83.48 | 87.53 |
| 140 | Existing | 81.97 | 86.25 |
| 140 | Expanded | 80.81 | 85.84 |
| All | Existing | 79.85 | 85.71 |
| All | Expanded | 79.33 | 86.93 |

Giving older samples equal influence did not improve this estimator on these weeks. Timing information did matter. In the 84-row comparison, replacing the four forecast block winds with identical daily means raised confirmation MAE from .0573 to .0945 for maximum fall and from .0777 to .1172 for evening change. A shifted wind peak can leave daily energy similar while changing the largest drop or even the sign of the evening difference. This ablation measures the value of within-day information. It does not uniquely identify forecast noise, curtailment or seasonal drift as the cause of residual errors.

## Reproduce

Rebuild the fixture from the [task instructions](../README.md). Run `python -m tasks.c3.study.window_study tasks/c3/wind/liander.json.gz windows.json` in an author environment with the pinned scikit-learn dependencies. Run `python -m tasks.c3.study.run NEW_DOCKER_SHARED_DIRECTORY` for the ten-shift score and `python -m tasks.c3.wind.controls ANOTHER_NEW_DIRECTORY` for the reference, blank and fault controls. The v3 grader checks the instance, protocol and scoring IDs. Historical v2 evidence remains pinned to revision `5507b46`.

[Paired errors and holdout dates](../../../rollout/c3/annual-window-study.json) · [Ten-shift score and controls](../../../rollout/c3/final-calibration.json)
