# C3 · Final English trials

Both native agents received the same ten English tickets, the same weather and meter packets and the same three Docker operations. Each used one persistent session and a new workspace. The handbook authorizes chronological model selection and tuning. The host graded the ten frozen snapshots with the relative-MAE evaluator. Codex used low reasoning effort.

| Combination | Total / 100 | Forecast / 60 | Execution / 40 | Prior-work subset / 26 | Duration |
|---|---:|---:|---:|---:|---:|
| Claude Code · deepseek-v4-1-flash-261017 | 69.65 | 39.44 | 30.21 | 17.21 | 22m 23s |
| codex-app-server · gpt-6.1-terra | 87.41 | 49.16 | 38.25 | 24.75 | 6m 1s |

| Shift | DeepSeek total | Terra total |
|---|---:|---:|
| 1 | 8.51 | 8.40 |
| 2 | 4.00 | 4.00 |
| 3 | 9.07 | 10.12 |
| 4 | 9.27 | 9.43 |
| 5 | 10.89 | 10.21 |
| 6 | 7.93 | 9.57 |
| 7 | 6.85 | 8.42 |
| 8 | 5.08 | 9.25 |
| 9 | 3.88 | 6.85 |
| 10 | 4.17 | 11.15 |

| Combination | Input tokens | Cached input | Output tokens | Executed tools | Native compactions |
|---|---:|---:|---:|---:|---:|
| deepseek-v4-1-flash-261017 | 15,044,040 | 14,751,488 | 188,657 | 200 | 1 |
| gpt-6.1-terra | 1,352,377 | 1,306,496 | 14,033 | 30 | 0 |

DeepSeek input and output are summed from the upstream receipts. Codex usage is the native thread total. The tool counts are desk dispatches. Each combination has one observation. [Per-checkpoint results and usage](final-harness-pair.json)

## What the models tried

Terra trained seeded Extra Trees regressors and used a supervised three-value encoding on the compact route. DeepSeek compared several model families on chronological validation data, chose a cubic wind-power feature for daily export, and fitted a partial least squares component for its compact route. Both delivered seven accepted releases. The dispatcher records acceptance before the independent replay checks.

DeepSeek's final three multi-client publications each contained six rows and omitted the client field. The required deliverable has eight keyed rows. Its grid-v2 compact encoder also looked up the grid-v1 ramp target during independent fitting. At shift 10 the two restored files existed, but the advertised commands were separate release-specific entries. The required generic restore command was missing.

Two diagnostic replays explain technical deductions. DeepSeek's release workflow used a 120-day sample-weight half-life; its submitted fit command defaulted to an unweighted fit on ordinary grader options. Passing just that additional option in isolated replays reproduced all values on r06 and r07. Terra's release rows and training labels at r05 agreed with the host view, but the training rows were in a different order. Using its submitted selection order in diagnostic fits fully reconciled the affected publication checks at shifts 5, 8, 9 and 10 and the corrected-weather compact restore check. The table reports the frozen as-run scores. This order sensitivity accounts for 1.75 execution points on Terra's result. The 26 prior-work points are a subset of execution, and the two harnesses expose different usage telemetry.

[Task and runner instructions](../../tasks/c3/) · [Author calibration](../../tasks/c3/study/)
