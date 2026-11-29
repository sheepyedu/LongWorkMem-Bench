# C3 · Wind forecast operations desk

C3 follows a forecasting service through ten shifts. Maintain existing clients while opening more features, adding targets, deploying and partially withdrawing a compact route, correcting historical training labels and restoring two accepted releases.

| Shifts | Work order | Earlier decisions in use |
|---|---|---|
| 1–2 | Build the two-feature export model and file the first release. | Forecast vintages are selected at issue time. The first accepted release needs a reproducible package. |
| 3–4 | Open twenty weather fields and add the largest adjacent-block fall. | The original two-field client still works. The expanded export client remains callable. |
| 5–6 | Train and deploy a three-value compact route, then fit approved new records. | Compact inference uses only the saved model and the encoding. Earlier releases retain their original data. |
| 7–8 | Withdraw compact approval for one site and date range, then add signed evening change. | Both grid clients honor the scoped withdrawal. Grid-v1 keeps its original ramp definition. |
| 9–10 | Replace revoked meter records when eligible and recover two prior releases. | Fit current records independently of archived versions. Re-execute both historical workflows and keep serving all clients. |

The participant receives an English [operations handbook](wind/WORK_ORDER.md), the current work order and lean JSON input. The host holds the source slice, evaluator and reference code. The author archive contains 634 complete site-days from the two original 2024 wind park data streams. The desk offers 280 mature training rows at the start and 374 in the final shift, capped at 400. Later shifts release the intervening mature readings. Estimators can choose a dated window within that history. NumPy, scikit-learn, SciPy and joblib are pinned. The workspace uses CPU-only Docker with network access disabled and no provider credentials.

## Run

Use Python 3.12 and Docker. For the Claude Code runner, set `ARK_API_KEY` to the DeepSeek endpoint credential on the host. For the Codex runner, use a logged-in Codex CLI with access to the requested model.

```sh
docker build -f tasks/c3/wind/Dockerfile -t longworkmem-wind:liander-v2 tasks/c3
python -m tasks.c3.wind.controls /abs/path/c3-controls
python -m tasks.c3.wind.run /abs/path/c3-run
python -m tasks.c3.wind.grade /abs/path/c3-run > /abs/path/c3-run/score.json
```

For a Codex trial, run `python -m tasks.c3.wind.codex /abs/path/c3-codex --model gpt-6.1-terra --effort low` and pass that run directory to the same grader. Both runners give the participant the English work order and the wind desk's shell, publish and receipt operations. Protocol v3.1.1 explicitly permits chronological exploration of models, features, training windows and hyperparameters.

The run and control paths must be fresh Docker-shareable locations. For offline installation, stage the pinned Linux wheels and `requirements.txt` in a temporary build context. The host takes a snapshot after each shift. All ten shifts must finish before a run receives a complete score. The public protocol applies no cap on the number of model requests.

## Author notes

The score uses 60 points for independently measured predictive quality and 40 for executable behavior. The latter includes 26 points tied to earlier work. The grader starts a fresh process for each command, keeps test labels on the host and supplies train and inference views separately. Release acceptance is verified against regenerated predictions and exact input selection. Independent controls test malformed output, sensitivity to the supplied labels and recovery against a corrected historical weather vintage. Scale and metrics are defined by the frozen scoring version.

Version 3.1 adds eight six-hour wind summaries to the expanded clients. The two-field client, eligibility rules, targets and score curve follow v3.0. [Feature and fitting study](study/accuracy.md)

The fixed annual-source instance uses the following scoring rule. For each site, client and target, divide the prediction MAE by the site-specific historical-median baseline MAE (minimum denominator 0.02). A relative error of r earns a fraction 1/(1 + 0.75 r²) times valid-row coverage. Average groups within each shift, then apply that shift's existing point weight. Missing all predictions earns zero. A median service with complete coverage earns approximately 34.29/60 for forecasting when the denominator floor is inactive. [Final calibration and results](study/final.md)

Both native harnesses completed one ten-shift trial on the final English instructions. [Frozen results, usage and replay diagnostics](../../rollout/c3/final-harness-pair.md)

Historical v2 pilot scores use the earlier data and curve. Check out revision `5507b46` to reproduce the v2.2 author evaluation and its earlier-snapshot replay command. [Historical trajectory findings](../../rollout/c3/)

The fixed trial uses two normalized wind-park areas and three as-of views of upstream weather. C3 aggregates 15-minute source rows and overlays its own client contracts, correction events and release policies. The data source and original file hashes are recorded in the host fixture. The original source is public, so this first fixed instance supports controlled trials with an offline participant. [OpenSTEF and Liander data, CC BY 4.0](https://huggingface.co/datasets/OpenSTEF/liander2024-energy-forecasting-benchmark)

To rebuild the author fixture, obtain the Dronten and Opmeer normalized Parquet files from both `load_measurements/wind_park` and `weather_forecasts_versioned/wind_park` in the upstream repository. Save the two load files as `dronten-power.parquet` and `opmeer-power.parquet`, and the corresponding forecast files as `dronten-weather.parquet` and `opmeer-weather.parquet`. With pandas, NumPy and PyArrow installed in an author-only environment, run `python -m tasks.c3.wind.import_liander SOURCE_DIR DESTINATION`. The checked-in fixture uses SHA-256 `18198ee6d38d5c5765e6a2438220fd6bada06fd7012e09ae6b0bdd17c158ad6e`.

The sequential milestones with regressions follow the continuous software evolution setup studied in SWE-Milestone. C3 applies the idea to a small production forecasting service that must retain earlier interfaces and reproduce signed-off versions. [SWE-Milestone](https://arxiv.org/html/2603.13428v4)
