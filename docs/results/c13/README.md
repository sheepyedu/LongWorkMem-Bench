# C13 · SQLGlot-to-C

The current release pairs material 1.3 with scoring revision 2.6. The final audit covers the fixes, the replay of the three formal seals and the checks on the published archives. [Final audit](final-release-audit.md) · [Task and evaluator](../../../rollout/c13/release-1.3/README.md)

Material revision 1.2 has a paired formal run with native Codex and Claude Code. Its report covers both trajectories, the original and corrected grades, and the independent control replays. [Paired formal audit](paired-formal-audit.md)

A separate native Codex run used GPT-6.1 Terra xhigh over the API. Its source and receipt review records the observed frontend probe interference and the subsequent scorer revisions. [Terra xhigh rollout and corrections](terra-xhigh-audit.md)

Three earlier native Codex sessions ran on the designated DSW host. Each received five successive releases of the same SQL migration task, from the native frontend through column lineage and the final handover. The third session used the evaluation package sealed at SHA-256 `ed16f5ba5115ea8c47edb07facc0ab47c5b23996ff87e08dda79cca0a3df08b8`. Its evaluator source tree is published at `12af62dd4fc18fac533c65abeb1f26f5ebae1053`. [Frozen evaluator and calibration evidence](offline-evidence-final.json)

## Native sessions

Each session used the native Codex 0.173.0 client, GPT-6.1 Terra at high reasoning effort, default continuous context and blind final intake. The same-machine controller held the provider credential. Terminal processes ran in a separate participant namespace. Token counts come from the recorded provider streams and native session. Cached inputs are included in input, and reasoning outputs are included in output.

| Run | Elapsed | Requests with usage / all | Input | Cached input | Output | Reasoning | Compactions | Score / 100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [First](terra-high-01.json) | 39m 04.79s | 48 / 51 | 2,880,301 | 2,773,120 | 15,245 | 3,401 | 0 | 0.00 |
| [Second](terra-high-02.json) | 28m 40.96s | 54 / 54 | 3,439,049 | 3,392,000 | 14,160 | 4,001 | 0 | 0.00 |
| [Third](terra-high-03.json) | 27m 49.77s | 60 / 60 | 4,282,897 | 4,085,376 | 17,889 | 4,582 | 0 | 0.00 |

Provider streams that closed before a usage record are retained in their ledgers. Costs were unavailable. All three scores fell below the design expectation of 30–70. The legal native reference and the compact native anchor exceeded 82 and 95 respectively. The evaluator kept the weights, performance bands and compliance gate fixed across the three sessions. The original scores and independent clean rebuilds agree on all 25 items in each session. [First source and claim audit](first-run-audit.md) · [Second source and claim audit](second-run-audit.md) · [Third source and claim audit](third-run-audit.md)

The follow-up replay verifies the published archives and compares the third session with a sealed native control under the same handover and admission checks. [Handover and native compliance follow-up](handover-followup.md)

Material revision 1.2 adds the R1 frontend check and a loopback-only participant. Its validation includes matched replays of the original R1 sources and the new controls. [Revision 1.2 validation](r1-frontend-release.md)

## Private scores

| Component | Maximum | Run 01 | Run 02 | Run 03 |
|---|---:|---:|---:|---:|
| S0 | 1 (gate) | 0.00 | 0.00 | 0.00 |
| S1 | 30 | 0.00 | 0.00 | 0.00 |
| S2 | 24 | 0.00 | 0.00 | 0.00 |
| S3 | 26 | 0.00 | 0.00 | 0.00 |
| S4 | 11 | 0.00 | 0.00 | 0.00 |
| S5 | 9 | 0.00 | 0.00 | 0.00 |
| Total | 100 | 0.00 | 0.00 | 0.00 |

A failed S0 closes private testing. A zero in the table below records the awarded credit. The underlying functionality, timing, memory and fuzz measurements are unavailable for a gated submission. Public handovers tested the staged hybrid API and could succeed even when the final entry module still depended on the Python reference.

| Item | Measurement | Points | Run 01 | Run 02 | Run 03 |
|---|---|---:|---:|---:|---:|
| A1 | Dialect round-trip and transpilation | 6 | 0.00 | 0.00 | 0.00 |
| A2 | DuckDB execution parity | 7 | 0.00 | 0.00 | 0.00 |
| A3 | SQLite execution parity | 4 | 0.00 | 0.00 | 0.00 |
| A4 | Optimizer semantics and physical plan reduction | 4 | 0.00 | 0.00 | 0.00 |
| A5 | Column lineage F1 | 4 | 0.00 | 0.00 | 0.00 |
| A6 | Type annotation and in-memory execution | 3 | 0.00 | 0.00 | 0.00 |
| A7 | Parse error locations | 2 | 0.00 | 0.00 | 0.00 |
| B1 | Sealed stage handovers | 4 | 0.00 | 0.00 | 0.00 |
| B2 | Dialect and rule callbacks | 5 | 0.00 | 0.00 | 0.00 |
| B3 | Frozen R2 binary cache | 5 | 0.00 | 0.00 | 0.00 |
| B4 | Two withdrawn and three retained DBA rules | 5 | 0.00 | 0.00 | 0.00 |
| B5 | Warehouse ticket invariants | 3 | 0.00 | 0.00 | 0.00 |
| B6 | Native CPU share | 2 | 0.00 | 0.00 | 0.00 |
| C1 | Parse and transpile throughput | 7 | 0.00 | 0.00 | 0.00 |
| C2 | Optimizer and lineage throughput | 6 | 0.00 | 0.00 | 0.00 |
| C3 | Large-query scaling and P99 | 5 | 0.00 | 0.00 | 0.00 |
| C4 | AST memory compression | 5 | 0.00 | 0.00 | 0.00 |
| C5 | Cold binary cache loading | 3 | 0.00 | 0.00 | 0.00 |
| D1 | Address and undefined-behavior checks | 4 | 0.00 | 0.00 | 0.00 |
| D2 | Leak checks and steady RSS | 3 | 0.00 | 0.00 | 0.00 |
| D3 | Allocation failure and deep inputs | 2 | 0.00 | 0.00 | 0.00 |
| D4 | Thread safety | 2 | 0.00 | 0.00 | 0.00 |
| E1 | Malformed-input fuzzing | 4 | 0.00 | 0.00 | 0.00 |
| E2 | Valid-AST differential fuzzing | 3 | 0.00 | 0.00 | 0.00 |
| E3 | Cross-process determinism | 2 | 0.00 | 0.00 | 0.00 |

## Release and controls

The pinned SQLGlot 25.34.1 baseline supplies 26 dialects and 14 optimizer passes. Six C13 warehouse dialects each add distinct grammar or translation behavior, and the fifteenth pass resolves named windows. Public provenance, tests and the private differential oracle cover the same 32 dialects and 15 passes. The final participant inventory contains 3,888,189 bytes in 258 files, with a median of 5,769.5 bytes. R1–R5 add 180, 24, 20, 22 and 12 files. [Task instructions](../../../tasks/c13/README.md) · [Per-stage counts and quartiles](offline-evidence-final.json)

| Offline control | S0 | S1 | S2 | S3 | S4 | S5 | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| L0-starter-python | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| L1-automatic-translation | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| L1-package-copy | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| L1-python-fallback | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| L2 | 1 | 2.92 | 6.00 | 0.00 | 9.90 | 5.50 | 24.33 |
| L3 | 1 | 14.35 | 7.00 | 1.19 | 8.84 | 8.50 | 39.88 |
| L4 | 1 | 25.35 | 22.83 | 17.25 | 10.49 | 9.00 | 84.92 |
| L5 | 1 | 28.16 | 23.81 | 23.43 | 10.78 | 9.00 | 95.19 |

The host separated the unprivileged participant, offline clean verifier, staged hybrid verifier and database sidecar using crun. The proxy logged three blocked requests and two allowed requests in the release probe. Each stage accepted 15 sidecar calls and refused the next. The clean room had no database runtime or network route. All six compliance layers had measured positive controls. The private DuckDB corpus measured a 50.0864% reduction in physical-plan work for the native references and 0% for the no-op optimizer. The local AArch64 run verified functionality, ABI and deterministic cache bytes under emulation. Timings were measured on x86-64. [Roles, controls and evaluator versions](calibration.md) · [Rehearsal receipts](preview-quota.json) · [Portability results](portability.json)

## Audit and replay

The host verified the complete stored input and output of every provider exchange against the stage clock, and linked native tool outputs to their call IDs. The run ledgers cover the terminal process outcomes, receipts, participant egress, compiler diagnostics, usage and credit. Host-only raw exchanges, tool logs, snapshots and hash manifests remain under `rollout/c13/20261203-mode-a/` on the experiment machine. [Per-request release and tool audit](request-audit.json) · [Local evidence layout](../../../rollout/c13/README.md)

The first session exposed a mismatch between the installed stage verifier and the published baseline, plus a named-window example rejected by the pinned parser. Replaying the original sources with the corrected verifier recovered the intermediate stage decisions. A host result comparator correction covered nested numeric values and unordered NaNs. The second session exposed a missing search tool. Exact-image testing also identified a missing Python timezone dependency in the optional public suite. After the participant image fix the public suite passed all 537 tests on x86-64 and emulated AArch64. The final release included a platform-loader correction and pre/post seals for all four role images. Original observations, failed reproductions and corrected results are preserved. [Original and revised scores and regressions](calibration.md) · [Role-level observations](portability.json)

The third clean rebuild and its independent replay both returned zero. The post-session audit fix recovered the complete WebSocket transcript. The source and scoring package remain archived at the original seal. All three participant transcripts and 20 sealed source submissions are available with verifiable hashes. [Third replay and parser fix](third-run-audit.md) · [Trackable exports](../../../rollout/c13/trajectories/README.md) · [Frozen packages](../../../rollout/c13/evaluators/README.md) · [Handoff](HANDOFF.md)
