# D17 · Public trajectory indexes

[Full report](../../../docs/results/d17/) · [Calibration](calibration.json) · [Gold replay](gold/) · [Commission](../../../tasks/d/d9/)

| Native client | Ten orders | W04 from W03 | W07 from W06 |
|---|---|---|---|
| Codex · GPT-6.1 Terra | [50 → 82](terra/) | [8 → 18](terra-w4/) | [0 → 12](terra-w7/) |
| Claude Code · DeepSeek 4.1 Flash | [58 → 86](flash/) | [0 → 4](flash-w4/) | [0 → 12](flash-w7/) |

Arrows compare frozen and final scores on identical artifacts. Each session has a 1-based window index, request and tool counts, canvas statistics, seal digests, window metrics, original and reviewed checks, and a change list. Across all six sessions, records.jsonl contains 5,292 source records. Each line identifies a stream, sequence, window, scope, size, SHA-256 digest and automated flags. Repeated history can produce repeated flags. See the audit report for the Flash W04 finding.

The record indexes exclude message text, raw histories, account and session identifiers, credentials, model reasoning, images and Blender source from participants. The evidence_ref column refers to the original protected run directory. Full run folders also include the separate visual assessment, both isolated comparisons and host/container measurements. The local archive inventory is in the [report appendix](../../../docs/results/d17/large-files.tsv).
