# S13 · Final native campaigns

| Final masked market | Windows | Official score / 100 | Public orders and execution ledger |
| --- | ---: | ---: | --- |
| Codex · GPT-6.1 Terra high | 90 | 12.36233 | [90-window trajectory](quarterly-terra-01/actions.jsonl) |
| Claude Code · DeepSeek 4.1 Flash | 90 | 40.57999 | [90-window trajectory](quarterly-deepseek-01/actions.jsonl) |

Each public row contains the ordered tool names and original line hashes, every submitted order, the exchange ledger and account values at both ends of the window. The operator release includes the full native logs, reports, tool results, dated market archive, Docker images and checksums. [Full original archives](https://github.com/sheepyedu/LongWorkMem-Bench-artifacts/releases/tag/s13-alpha-desk-final) · [Replay instructions](../../tasks/s13/README.md#running-the-frozen-release)

## Historical v2 calibration campaigns

| Condition | Settled windows | Score / 100 | Net return | Reported input tokens | Reported output tokens | Native compactions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| masked-full-vault | 90/90 | 19.64 | +3.58% | 44,298,287 | 26,565 | 1 |
| ticker-only | 90/90 | 11.08 | +1.13% | 36,392,369 | 17,662 | 0 |

Both campaigns used native Codex 0.172.0 with GPT-6.1 Terra and low reasoning effort. Provider usage is missing for one interrupted stream in each run. The masked policy used 16 searches and received 32 distinct snippets. It opened no full documents and wrote no notebook pages. W88 contains one native context-compaction event. Both campaigns continued after one transport reconnection.

The public window index records all 180 decision windows with counts and raw transcript hashes. The private archives include all provider-visible input items, ordered request indices, native events, prompts, tool returns, settlement, original scores, corrected scores and window-level review. The final corpora and grader do not enter the participant's filesystem.

[Itemized scores and measured usage](scores.json) · [All 180 window receipts](windows.jsonl) · [Trajectory audit](../../docs/results/s13/trial-audit.md)

[Paired masked-market quarterly scores and private archive digests](quarterly-scores.json) · [180 quarterly window receipts](quarterly-windows.jsonl) · [Quarterly scoring and post-run adjudication](../../docs/results/s13/quarterly-review.md)
