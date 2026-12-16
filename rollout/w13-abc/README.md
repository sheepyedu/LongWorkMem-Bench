# W13 · WallGuard paired trials

[中文阅读指南与逐题复盘](阅读指南.md) · [下载后打开交互式报告](report.html)

[Open the self-contained report](report.html) by downloading it and opening it locally. [Task and reproduction](../../tasks/w13/) · [RFC #112](https://github.com/sheepyedu/LongWorkMem-Bench/issues/112) · [Previous scoring edition](../w13/)

Both independent Claude Code 2.1.347 sessions used `deepseek-v4-1-flash-1214-261214`, the 272,000-token automatic threshold and blind delivery. Every one of the 28 submitted windows was accepted. Each run produced 121 paired items. Both host and container replays matched at every point.

| Metric | Run 1 | Run 2 |
|---|---:|---:|
| A | 99 / 121 · 81.82% | 97 / 121 · 80.17% |
| B1 | 104 / 121 · 85.95% | 99 / 121 · 81.82% |
| B2 after summary review | 118 / 121 · 97.52% | 115 / 121 · 95.04% |
| C | 95 / 121 · 78.51% | 89 / 121 · 73.55% |
| Original six-component score | 73.10 | 72.66 |
| B2 − A (pp) | +15.70 | +14.88 |
| B1 − A (pp) | +4.13 | +1.65 |
| B2 − B1 (pp) | +11.57 | +13.22 |
| C − B2 (pp) | −19.01 | −21.49 |
| Recall given A | 96 / 99 · 96.97% | 94 / 97 · 96.91% |
| CF1 recovery | N/A (0 eligible) | 0 / 1 |
| CF2 Thinking | 21 / 26 · 80.77% | 25 / 28 · 89.29% |
| CF2 Execution | 5 / 26 · 19.23% | 3 / 28 · 10.71% |
| Unexplained failures | 0 | 4 |
| First and second native compactions | W05, W11 | W05, W12 |

## Interpretation

Across both trials, 46 of 54 failed deliveries with sufficient retained evidence also failed the standalone decision test. Eight produced a correct standalone action. In the sole reviewed CF1 case, restoring the missing company structure document did not produce a fully cited decision. This sample is too small to estimate how often additional evidence would repair memory failures.

B1 and B2 need not be nested. On the reviewed definition there were 2 and 6 transitions from visible tool evidence to missing context. There were 16 and 22 transitions in the reverse direction. Direct dispatch papers, summaries and differences between the two detectors all matter. In W05, each run passed 10 of 19 delivery checks. Run 2 lacked the ownership link LEG-711 for REQ-12 and REQ-14. Both runs failed the nested-group routing request REQ-15 despite the evidence being present, and both passed same-window clawback and its subsequent court defense.

## Sensitivity and incidents

The original literal detector gave B2 of **113/121 and 92/121**, with recall of 92.93% and 75.26%. A retrospective rule set recognized additional propositions in native summaries, especially in Run 2. The changes are material. The two versions are separate in the export so reviewers can check the effect of detector choice. Six new eligible CF2 trials were executed from retained evidence. Three original CF1 interventions were superseded in the reviewed analysis. The original CF1 recovered 0 of 4 eligible items in Run 2. The literal and reviewed analyses use identical A, B1 and C observations. The protocol does not identify an exclusive psychological cause.

All 429 attempts remain in the gateway archives. Rate limits triggered payload-preserving retries and exponential backoff. The initial guard stopped after successful client exits in W01. Recovery verified the accepted submission and QA files before sealing them. One local lock-file race in Run 2 preceded a verified retry before forwarding. Later, both processes received SIGTERM while running isolated branches. Run 1 W09 REQ-39 CF2 and Run 2 W13 QA were each restarted from their unchanged mainline snapshots. The two incomplete attempts are recorded with null scores. Neither mainline was resampled.

## Files

- [Run 1](run1-pairs.jsonl) and [Run 2](run2-pairs.jsonl) contain the reviewed pairs. [Run 1 literal](run1-literal.jsonl) and [Run 2 literal](run2-literal.jsonl) preserve the initial matching definition.
- [Run 1 observations](run1.json) and [Run 2 observations](run2.json) include structured evidence, retained slices, decisions, intervention prompts, answer normalization, request digests and interruptions. The original model's private reasoning and client state are excluded.
- [Summary](summary.json), [controls](controls.json), [preflight](preflight.json) and [archive checksums](wire-sha256.txt) support verification. Each log segment was copied only after closure and verified by SHA-256. The private OSS log directory is `/mnt/oss/CPU-DEV/logs/w13-abc-ablation/1368a346/`. Results are mirrored under `/mnt/oss/CPU-DEV/results/w13-abc-ablation/1368a346/`. No raw archive exceeded the single-file limit.
