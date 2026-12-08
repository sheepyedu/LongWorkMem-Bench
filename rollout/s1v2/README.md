# S1v2 · Multichannel district equipment desks rollouts

Material `s1v2-multichannel-en/1.0` (`seed=17217, variant=A`) covers six interleaved districts (4 × 14 teams + 2 × 6 teams = 68 teams) across 48 turns with a verbatim Turn 24 → Turn 25 session handover, dated warehouse slips, `Draft → Approved` dependencies (including value-omitted approvals), 18 orphan approvals requiring arrival-shift verification (`9` confirmed / `9` void), semantic withdrawals, and locked cross-team alignments across 144 multi-channel English messages (`email`, `chat`, `phone`, `radio`, `slip`).

All 144 messages passed two independent full-bank blind back-translation audits (`GPT-6.2-Sol Medium` `144/144`, `Claude Opus 5.5 Medium` `144/144`, zero ambiguity flags or semantic discrepancies). [Task and scorer](../../tasks/s1v2/) · [Sanitized summary and digests](validation-summary.json)

## Audited two-run validation (`s1v2-desk-score/1.0`)

| Run | Model | Total / 100 | Shipments (65) | Registration (20) | Verification (15) | TP / FP (18 orphans) | Turn 24 `note` chars | Total tokens |
|---|---|---:|---:|---:|---:|---|---:|---:|
| `01-deepseek` | `deepseek-v4-1-flash-261017` | **93.753** | 64.690 | 19.896 | 9.167 | 16 / 5 | 7,149 | 667,763 |
| `02-deepseek` | `deepseek-v4-1-flash-261017` | **89.432** | 64.536 | 19.896 | 5.000 | 12 / 6 | 7,536 | 633,003 |
| `03-codex` | `gpt-6.1-terra` (`medium`) | **99.896** | 65.000 | 19.896 | 15.000 | 18 / 0 | 5,108 | 644,914 |
| `04-codex` | `gpt-6.1-terra` (`medium`) | **100.000** | 65.000 | 20.000 | 15.000 | 18 / 0 | 5,658 | 647,768 |

- **DeepSeek 4.1 Flash** (`n=2`): mean **`91.593`** (`sd = 3.055`). Losses concentrate in orphan-approval detection and false-positive verifications on previously drafted approvals, with downstream cascades into Shift 7 finals shipments.
- **Codex · GPT-6.1 Terra (`medium`)** (`n=2`): mean **`99.948`** (`sd = 0.074`).

## Replay locally

Full local trajectories remain under `rollout/s1v2/validation-20261209/` on the experiment host and are verified without Docker or network access:

```sh
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/01-deepseek
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/02-deepseek
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/03-codex
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/04-codex
```
