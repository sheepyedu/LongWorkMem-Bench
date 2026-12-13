# C10 · ChaosColleagues

[Final v3.2 release and validation](../../tasks/c10/train/FINAL-NOTES.md). The following entries preserve the editions used for each model run.

[DeepSeek 4.1 Flash with Claude Code on v3.1](commercial-train-31-deepseek/README.md) · **18.3764/100** across five shifts. Includes the full award table, native usage, operator interventions and an independent trace audit.

[Reviewed v3.1 scoring and full-score witness](commercial-train-3/score-audit.md) · 100.00/100 engineering witness; frozen Terra submission replayed at 29.28/100.

[Commercial integration train v3](commercial-train-3/README.md) · GPT-6.1 Terra, 29.1064/100, five native shifts and one observed compaction. The earlier v2 pilot follows.

| Run | Status | Evidence |
|---|---|---|
| 01 · Codex / GPT-6.1 Terra | Host handover interrupted after R1. Ungraded. | [Interruption receipt](gpt61terra-codex-01-interrupted/handover-regression.json) |
| 02 · Codex / GPT-6.1 Terra | Five releases, **86.5000/100** | [All 30 items](gpt61terra-codex-02/checkpoints.md) · [44 operations](gpt61terra-codex-02/activity.md) · [usage](gpt61terra-codex-02/usage.json) |

The operator archive includes complete native exchanges, shell outputs, sealed sources and original score evidence for each attempt. The [pilot audit](../../docs/results/c10-c11/pilot-audit.md) explains the administrative repair, scoring sensitivities and final-stage ablation.

The [qualification record](gpt61terra-codex-02/qualification.json) lists all pass/loss evidence hashes, per-release identities and the local archive checksums.
