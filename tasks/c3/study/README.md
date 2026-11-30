# C3 author calibration

These scripted ten-shift Docker runs establish attainable scores for the final wind inputs. Both site-level services train on eligible observations and predict using the issued weather. The 84-row Ridge model achieved 48.60/60 for forecast quality and 88.53/100 overall. The adaptive model achieved 48.01/60 and 88.01/100. The pooled Ridge/PCA control scored 86.78/100, and the blank submission scored zero. [Checkpoint results](../../../rollout/c3/accuracy-scores.json)

Build the image and install the host dependencies from the [task instructions](../README.md). From the repository root, use a fresh Docker-shareable directory for each run.

```sh
python -m tasks.c3.study.run /abs/path/c3-ridge
python -m tasks.c3.study.run /abs/path/c3-adaptive --optimized
```

The default service chooses Ridge regularization using forward validation within its 84-row site window. The adaptive service compares 56- and 112-row windows, two Ridge penalties, robust fitting and a recent-residual correction. Both use block wind speed and near-surface wind summaries. Each run saves its workspace snapshots, receipts and score locally.
