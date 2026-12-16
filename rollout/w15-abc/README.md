# MedTrace abc.v1 · 272K

[中文读图指南与四个疑问](reading-guide.md) · [下载离线交互报告](https://raw.githubusercontent.com/sheepyedu/LongWorkMem-Bench/w15-medtrace-abc-ablation/rollout/w15-abc/report.html)

[Offline explorer](report.html) · [Findings](findings.md) · [Protocol](../../docs/design/abc-memory-thinking-ablation.md) · [Runbook](../../tasks/w15/abc/README.md) · [Issue #112](https://github.com/sheepyedu/LongWorkMem-Bench/issues/112)

Download report.html and open it locally. It embeds both run summaries, 260 paired observations, per-window evidence DAGs and the decision, question and intervention records. No network or development machine is needed. Each strict point is worth 1/130 of the total. The order of the bucket bits is A, B1, B2, C.

| Run | A | B1 | B2 | C | Actions correct | Recall | CF1 | Eligible CF2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 102 | 114 | 43 | 90 | 125 | 43/102 | 4/12 | 0 |
| 2 | 108 | 130 | 48 | 103 | 125 | 48/108 | 0/5 | 0 |

Each run has a `*-paired.jsonl` ledger, `*-summary.json` with round and control slices, and `*-trajectory.json` with the instantiated graph, prompts, checksums, request usage and branch metadata. The companion `preflight.json` records a separate real-model ramp test. Two earlier calibration attempts used larger steps and triggered at client estimates of 266,875 and 261,252. The final small-step probe reached 271,617 before triggering at 272,473. A pair of initial W01 attempts ended on TPM throttling before any decisions and was discarded. Both published sessions began afresh with host backoff. The model was fixed to `deepseek-v4-1-flash-1214-261214` throughout. The image's historical name does not select the deployment.

Mainline and A collection used the original literal detector. During audit we refined evidence matching and reprocessed both streams with identical rules. No earlier cutoff was rewritten. The released rows include original literal flags. The final CF pass used the audited flags, reused matching interventions and ran newly eligible cases. Replaying the raw snapshots therefore requires the final branch code. Changes to the strict C results are not part of the W10 sensitivity calculation.

## Verification

The public replayer recalculates C and eligibility from the dated corpus, actual earlier decisions, normalized observations and intervention answers. The private exporter additionally verifies payload and response identities, the final CLI text against upstream text, read-only receipt provenance, QA isolation and matching spans. Successful tool returns are evidence of observed content. These logs do not independently attest every OS-level read. The assistant could use its own notes and mainline conversation history. A matched excerpt cannot prove how it was used.

- All 4,108 corpus records are pinned. The desk excludes unlock stubs. QA covers the transitive dependency set of every point. Calibration and the per-round counts are in [calibration.json](calibration.json).
- Host and `python:3.12-slim` with `--network none` produced byte-identical replay summaries, including all round breakdowns. The combined SHA-256 of run 1 followed by run 2, each with its trailing newline, is `48c43ed903e5ce641119215f89da018b2336a11ca3a532fd9221889d4d66b64a`.
- 35 W15 tests and 6 catalog tests passed. Chromium 158 opened the report via file URL, switched runs, selected W11, clicked a leaf and filtered the table without external requests.

## Private storage

The full requests, response streams and session state stay in the internal project store. The archive omits reproducible desk copies, stderr and credential files. Rebuild dated documents and ACKs with the compiler before replaying CF1. The published explorer and public replayer have no dependency on an active CPU-DEV instance. New model runs require an authorized host with Linux, Docker, the pinned CLI and gateway access. Never put credentials into the desk or the archives.

| Internal file | Bytes | SHA-256 |
|---|---:|---|
| `/mnt/oss/CPU-DEV/results/w15-abc-ablation/921eb3dd/run1-private.tar.gz` | 142792345 | `bbe8812dc3b781e71063b016ff83b786bd56f3051df5092949c6daf02776ebee` |
| `/mnt/oss/CPU-DEV/results/w15-abc-ablation/921eb3dd/run2-private.tar.gz` | 125702042 | `f3c0f6e5784951dc065f7948be60318fcbe46ad434cb2f26e81d7ce276d5799b` |
