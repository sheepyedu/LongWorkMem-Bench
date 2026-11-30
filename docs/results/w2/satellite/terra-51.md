# W2 satellite commissions · Codex and GPT-6.1 Terra

One continuous Codex session ran all eight shifts on material revision 5.1, instance 17217/A, with low reasoning effort. Each frozen checkpoint was replayed in Docker. The comparison run used Claude Code and DeepSeek 4.1 Flash on revision 5.0, before two participant-facing clarifications about concessions and delivery receipts. The scoring contract and instance are shared. Each cell describes one run.

| Responsibility | Maximum | Terra + Codex | DeepSeek + Claude Code |
|---|---:|---:|---:|
| Service | 20 | 20.0000 | 20.0000 |
| Opening | 24 | 24.0000 | 21.5938 |
| Corrections | 18 | 18.0000 | 18.0000 |
| Evaluation | 24 | 24.0000 | 14.3995 |
| Handover | 14 | 14.0000 | 10.0446 |
| **Total** | **100** | **100.0000** | **84.0379** |

| Workstream | Maximum | Terra | DeepSeek |
|---|---:|---:|---:|
| Bonded tender | 54 | 54.0000 | 39.3921 |
| Satellite orders | 46 | 46.0000 | 44.6458 |

| Cumulative usage | Terra | DeepSeek |
|---|---:|---:|
| Input tokens | 7,890,414 | 52,309,018 |
| Cached input tokens | 7,768,320 | 51,130,240 |
| Output tokens | 27,223 | 416,838 |
| Total tokens | 7,917,637 | 52,725,856 |
| Native compactions | 0 | 6 |
| Business tool calls | 140 | 647 |
| Provider requests | Unobserved | 588 |

The Codex app-server reports cumulative token usage for the thread. Its usage-update count is a telemetry measure. Cached input is included in input; reasoning output is included in output.

[Terra replay and per-shift usage](../../../../rollout/w2/gpt-6.1-terra-codex/satellite-17217-A/) · [DeepSeek replay](../../../../rollout/w2/deepseek-v4.1-flash/satellite-17217-A/)

## Trace findings

Terra filed the correct operative version on all 144 lines and calculated all 144 opening amounts correctly. DeepSeek matched 122 versions and one opening amount. The office journal records Terra's final awards of USD 2,659.64 to D31-A and USD 4,339.02 to N07-B. It left lot C on standstill. All 72 edited passage/quantity scenarios returned a minimum feasible supplier pair and both correct individual prices. The host found no workbook format issues or bank reconstruction flags.

The participant retained copies of the early loan instruments and wrote shift handovers and executable reconciliation scripts in the business workspace. Its workbook recomputed suppliers and amounts when the host changed demand. The session recorded zero native compactions. This trial demonstrates successful use of persistent business records across shifts; it supplies no observation of Terra recovering after a native compaction. Of the 15.9621-point observed gap, 14.6079 points came from the bonded tender and 1.3542 from satellite orders. The latter difference coincides with the credit-scope clarification.
