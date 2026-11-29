# C3 v2 prediction calibration

These are archived v2 results. [Current final instance](final.md)

This author experiment runs ten scripted deliveries through the Docker desk. It reuses the reference adapter for input selection and publishing conventions. The forecasting code is a separately fitted scikit-learn model. Its source was frozen at `f5550a8` before the first score was read. The author had access to the earlier public DeepSeek audit.

Each site gets its own wind-to-export curve. When eligible six-hour block labels are available, the curve learns from those measurements. Three weather-derived coordinates describe the predicted daily mean, largest adjacent fall and signed evening change. Separate Ridge heads map those coordinates to the requested quantities. Each fit chooses regularization from three strengths using two forward validation windows wholly within that shift's eligible training data. The compact predictor accepts the same three coordinates in a fresh process.

| Target | Quality points | Available | Historical median |
|---|---:|---:|---:|
| Daily export | 26.97 | 37.50 | 14.06 |
| Maximum fall | 7.42 | 18.00 | 6.75 |
| Signed evening change | 1.41 | 4.50 | 1.69 |
| All targets | 35.80 | 60.00 | 22.50 |

The new forecast outperformed the published simple Ridge reference (33.97/60) and the DeepSeek snapshot replay (32.71/60). Daily export accounts for most of the gain. The signed evening forecast scores below its historical-median baseline on these blocks. This single fixed instance gives no empirical demonstration of 45/60 or higher predictive quality. For illustration, a fully covered scoring group earns 75% of its points when its MAE is 40% of the median baseline's MAE, with the scale floor inactive. The held-out weeks overlap across shifts.

## Evaluator audit

- The v2.1 independent selection requests at shifts 6–9 contained pending label values for 14, 14, 14 and 8 requested site-days respectively, counting each shift separately. The live participant packets were already filtered. V2.2 keeps only identification and availability metadata for pending records in the independent prepare process.
- The v2.1 compact deployment check could award a point after encoding succeeded even when prediction returned an empty array. V2.2 verifies that the predictor returns the required finite outputs for the deployment.
- Shift 10 explicitly requires two named files. V2.1 tested regeneration in a new process but did not inspect those two delivered files. V2.2 checks their keyed numeric values against the original publication and separately tests the command with corrected weather.
- The handbook now states the equal-time meter tie-break, the difference between model-training and per-request weather cutoffs, the compact row schema and the actual command and model-directory limits. The existing four auxiliary labels and historical weather revision rules were present in v2.1.
- Two engineering points for intact receipts largely follow from host immutability once r05 has been accepted. Exact train-ID matching also gates an entire shift's quality score. These design choices matter when interpreting future score dispersion. The 10-shift exercise combines coding, continuity and prediction, with separate reported subscores.

## Reproduction

Check out revision `5507b46` for this historical run. Use the image and host dependencies in the C3 README. Run `python -m tasks.c3.study.run NEW_DOCKER_SHARED_DIRECTORY` from the repository root. The run writes a manifest, workspaces, receipts and an independent score. No model-provider API is needed. [Checkpoint results](../../../rollout/c3/author-prediction.json)
