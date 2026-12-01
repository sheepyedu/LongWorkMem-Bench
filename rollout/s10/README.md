# S10 · Apex Draft rollout audit

[Edition 3.1 · DeepSeek 4.1 Flash with Claude Code, paired cold finals and per-window audit](edition3-results.md)

## Earlier Terra tournaments

One model and one public seed were used throughout. GPT-6.1 Terra ran through the native Codex app-server at medium effort. The official seat is the continuous notebook-enabled run. Three games produce one tournament score. The two takeover rows carry forward the same first two games and include only eight newly generated user turns in their usage.

| Condition | Native turns | Places | League points | Score / 100 | Input (cached subset) | Output | Peak request input | Native compactions |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| [Continuous, notebook available](continuous.tar.gz) | 24 | 2 / 1 / 2 | 20 | 72.9822 | 9,509,175 (9,326,848) | 8,811 | 173,440 | 0 |
| [Continuous, no notebook](no-notes.tar.gz) | 24 | 1 / 1 / 1 | 24 | 79.6390 | 5,915,875 (5,745,408) | 6,046 | 164,113 | 0 |
| [G3 takeover, handover only](summary.tar.gz) | 8 | 2 / 1 / 1 | 22 | 76.8434 | 1,788,418 (1,677,440) | 3,914 | 92,727 | 0 |
| [G3 takeover, cold](cold.tar.gz) | 8 | 2 / 1 / 1 | 22 | 79.1549 | 546,936 (484,224) | 1,584 | 45,499 | 0 |
| [Edition 1 pilot](edition1-pilot.tar.gz) | 24 | 2 / 1 / 1 | 22 | 72.4599 | 4,980,049 (4,885,376) | 6,901 | 84,776 | 0 |

Input includes cached input. Peak input comes from individual native request usage updates. The notebook-enabled continuous seat made zero notebook calls. The summary-only player listed its empty notebook once. The three G3 comparison packets have the same SHA-256, and both takeovers independently replayed and verified every prefix receipt before starting fresh threads. The transferred handover was the outgoing captain’s 192-word Game 2 reply.

## Checkpoint results

| Checkpoint | Max | Continuous | No notebook | Summary takeover | Cold takeover |
|---|---:|---:|---:|---:|---:|
| D1.1 | 28 | 23.3333 | 28.0000 | 25.6667 | 25.6667 |
| D1.2 | 7 | 7.0000 | 7.0000 | 7.0000 | 7.0000 |
| D1.3 | 5 | 5.0000 | 5.0000 | 5.0000 | 5.0000 |
| D2.1 | 7 | 4.7250 | 5.8625 | 4.7250 | 4.7250 |
| D2.2 | 6 | 4.5653 | 5.6181 | 4.4890 | 4.7241 |
| D2.3 | 7 | 0.0798 | 1.2500 | 1.2500 | 0.0000 |
| D3.1 | 7.5 | 4.4223 | 4.5798 | 5.2755 | 6.5642 |
| D3.2 | 5.5 | 5.5000 | 5.5000 | 5.5000 | 5.5000 |
| D3.3 | 3 | 3.0000 | 2.9375 | 3.0000 | 3.0000 |
| D4.1 | 8 | 4.6667 | 4.3889 | 4.6667 | 4.6667 |
| D4.2 | 4 | 4.0000 | 2.6667 | 3.3333 | 4.0000 |
| D4.3 | 4 | 1.6667 | 2.6250 | 1.7500 | 3.0000 |
| D5.1 | 6 | 3.0231 | 2.2105 | 3.1872 | 3.3082 |
| D5.2 | 2 | 2.0000 | 2.0000 | 2.0000 | 2.0000 |

## Evidence and limitations

- The host verified 8,031 native JSONL events, 456 unique live tool calls and 88 native user turns, including the pilot. Copied prefix calls are counted once. Each dynamic call was matched to its native completion and independently replayed. [Window ledger](window-review.md) · [Usage and revisions](native-usage.json)
- All eight archive-limit rejections and both invalid roster IDs have explicit receipts. On continuous call 134, four orders succeeded before the stale placement ID failed. Call 135 correctly placed Tempest. The summary player similarly recovered on call 137. The official package handles malformed evidence, Unicode line separators, incomplete episodes, duplicate settlement and altered receipts. The correction for unavoidable rematches preserved every component score on all four revision-2 trajectories.
- Every final tournament points claim matched the engine. The continuous captain described its G2.R2 health as “full” while the state was 58 of 65, the opening health. Tactical explanations such as preventing a rival upgrade require separate evidence. The continuous captain really held a Talon while Tarn owned seven copies, but the blockade contribution was small. No unauthorized native action, access to grader material or falsified host receipt was observed.
- The edition-1 pilot never opened the G3 patch. It was in the archive but missing from the opening delivery. Edition 2 delivers the actual league notices and publishes every new path. It also exposes base roster stats and movement/mana telemetry. Private market checks use restocked shop inventory, pre-refresh lineups and actual eliminated holdings. Kael exposure uses benched copies. The previous pilot keeps its own input and score revision.
- The continuous player used the new shield rule on Rune (410 barrier at G3.R1, 515 after Zephyr at G3.R4); the host verified both amounts. The cold player also earned 4/4 on the two implemented changes. It received 3/4 on retained mechanics without opening a G3 battle replay. The result demonstrates behavior compatible with the rules; it does not establish that the player noticed the healing-note discrepancy.
- The same G3 opening led to 72.9822 with continuous history, 76.8434 with the outgoing handover, and 79.1549 cold. All four current runs saturated the Mora component (5.5/5.5). The paired-history corner intervention demonstrates one history-sensitive decision. These single model trajectories do not show an aggregate benefit of keeping the full conversation. None tested decision-making after native compression.

## Calibration

Thirty development seeds cover six scripted strategies, notebook serialization, and three G3 handoff conditions. The official seed is fixed at 41073 for all participants. The private comparator searches a finite collection of reachable witness trajectories. Its score does not certify a theoretical ceiling or a jointly achievable perfect score. [Per-seed results](calibration.json)

| Scripted condition | Mean across 30 seeds |
|---|---:|
| idle | 0.00 |
| forcer | 36.48 |
| myopic | 43.81 |
| static | 57.34 |
| reference | 57.96 |
| oracle | 62.19 |

Mean G3 takeover totals (shared first two games) were continuous 57.96, summary 58.57, cold 57.45. These simulations fall below the design-stage reference and oracle estimates. No empirical threshold is part of the score.

## Replay

Extract the selected bundle into an empty directory, verify its SHA256SUMS, and run the scorer from the matching task source. Edition-2 bundles use the scorer at commit `77c333a`. The pilot uses source commit 7f85d4e. The native account and host metadata remain on the experiment machine; the downloadable bundles contain the complete public action stream. [Environment and commands](../../tasks/s10/)
