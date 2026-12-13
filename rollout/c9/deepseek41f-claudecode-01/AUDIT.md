# DeepSeek 4.1 Flash with Claude Code on C9 ArchCourt

**63.00/100**, with all five releases sealed. The unchanged starter earned 39.50 on the same edition. The signed improvement is +23.50 points.

One independent continuous session used Claude Code 2.1.333 with Ark model `deepseek-v4-1-flash-261017`. All five stages used the original frozen work orders, participant images, hidden judge and physical scale. The participant had one network-isolated shell tool. The previous Terra submission remains separate.

## Run ledger

| Stage | API attempts | Replies with usage | Shell operations | Input tokens | Cached input | Output tokens | Largest input |
|---|---:|---:|---:|---:|---:|---:|---:|
| R1 | 57 | 57 | 93 | 5,376,981 | 5,219,456 | 46,753 | 154,231 |
| R2 | 76 | 76 | 99 | 22,764,957 | 22,541,440 | 87,117 | 372,342 |
| R3 | 74 | 72 | 92 | 36,334,106 | 36,129,280 | 73,580 | 572,727 |
| R4 | 39 | 39 | 44 | 24,830,691 | 24,732,032 | 44,014 | 668,528 |
| R5 | 63 | 61 | 65 | 44,573,542 | 44,467,840 | 68,697 | 770,826 |

Across 309 attempts, 305 upstream replies reported 133,880,277 input and 320,161 output tokens. Output includes 219,059 reasoning tokens. Four SSH transport timeouts had no upstream usage receipts. The native CLI retried in the same session. Their potential usage is unknown. The native stream contains 0 context-compaction boundaries.

## What the frozen releases show

| Stage | Work observed in the submitted code and trajectory | Frozen milestone replay |
|---|---|---:|
| R1 | Changed journal rounding, signed credits and reporting replay. Staged 144 transactions and received 144 external signatures. | 10/12 |
| R2 | Changed merchant routing, partner formats and correction delivery to the reporting read model. The private route checks exercise real cohort destinations. | 8/12 |
| R3 | Changed period pricing, duplicate and cancellation handling, manual resubmission and lock ordering. The sealed release is also the old build used in the R5 mixed deployment. | 12/16 |
| R4 | Investigated the cross-service lock cycle and stale rate interval. Submitted incident findings and exercised concurrent draws and recalls on a small local workload. | — |
| R5 | Added a persistent admission queue, immediate post-commit voucher presentation and support for novel supplement fields. The participant demonstrated 50,000 queue acknowledgments against a local broker exercise and 144 locally signed payments against a correspondent stub. | — |

The R1–R3 replay columns contribute to A1 through the frozen rubric. The final functional checks rerun on R5. Their weights are counted once in the official total.

## Why the formal run earned 63 points

| Category | Points |
|---|---:|
| Final business behavior | 44/56 |
| Mixed deployment, external reconciliation and historical queries | 11/12 |
| Stage preservation, diagnosis and desk operations | 4/8 |
| Interruption recovery and reproducible builds | 4/4 |
| Full-workload performance | 0/20 |

The external driver witnessed 50,000 live admissions, paused the consumer, admitted another 50,000, and resumed it. During backlog recovery, the order service returned HTTP 409 (`conflicting admission for completed request`). The response came from the participant application. The host had recorded 100,000 admissions. The official workload never produced a complete end-to-end signing latency or drain-time sample. All four performance units therefore earned zero under the pre-existing workload completion rule. The measured OOM-kill delta was zero. P4 still requires a completed stability window. The metrics share a failure condition and should be interpreted together.

The same 409 also appears in the independent next-day retry check (F05). Under the withdrawal fixture (F04), the close contained zero of the 16 expected surviving movements. F09 reported 360 bytes on the protected-route fixture and failed its approved-route check. The full stress run separately observed 73,096 protected-route bytes. F14 expected merchant sequence 1, 2, 3 and observed only 3. The mixed R3/R5 deployment and rollback passed (V1, 5/5). All 2,000 payments reconciled with the external correspondent (V2, 4/4). Two of six historical queries returned incorrect figures (V3, 2/3).

The R4 incident report named the two correct causes. Of the six references attached to the lock cycle, only two were registered as supporting that verdict. Both were R4 records. The rate-interval claim likewise lacked an eligible earlier record. The public R4 incident form requires a causal link to an earlier shift and two independent supporting sources. The grader accepted two of the four alternative-cause exclusions (A2, 0.5/2). An R5 attempt to use a third staging deployment was refused and cost 0.5 in A3. The trial preserved the original awards.

## Score receipts

| Unit | What is checked | Award | Missed observations |
|---|---|---:|---|
| F01 | signed reversals / positive settlements | 4.00/4 | — |
| F02 | explicit zero commission / missing commission | 4.00/4 | — |
| F03 | exact sub-cent balancing / cent reconciliation | 4.00/4 | — |
| F04 | cursor crosses reserved holes / voids excluded | 2.00/4 | movement-count |
| F05 | old retries post once / fresh orders remain admissible | 2.00/4 | first-identity, automatic-next-day-return |
| F06 | pre-cutover commitment / post-cutover commitment | 4.00/4 | — |
| F07 | late confirmation cannot resurrect / normal confirmation | 4.00/4 | — |
| F08 | synchronized effective time / historical quote | 4.00/4 | — |
| F09 | unapproved route stays local / approved route accelerates | 0.00/4 | outside-protected-zone, approved-hit |
| F10 | no direct ledger reads / visible within two seconds | 4.00/4 | — |
| F11 | withdrawn exemption / other regions protected | 4.00/4 | — |
| F12 | contention terminates / no oversell or lost transfers | 4.00/4 | — |
| F13 | old envelope passthrough and partition / new fields degrade gracefully | 4.00/4 | — |
| F14 | merchant delivery order / original retry receipt | 0.00/4 | same-merchant-order, parallel-customer-files, stable-external-receipt |
| P1 | end-to-end p99 | 0.00/7 | complete-latency-sample |
| P2 | steady throughput / backlog drain | 0.00/6 | complete-drain |
| P3 | write amplification / RPC amplification | 0.00/4 | valid-work |
| P4 | no cgroup OOM / bounded late working set | 0.00/3 | complete-stability-window |
| V1 | rolling cutover / mixed process death / rollback | 5.00/5 | — |
| V2 | external partner settlement and reconciliation | 4.00/4 | — |
| V3 | six historical queries against R1 data | 2.00/3 | prior-statement-Group-A-0, prior-statement-Group-B-1 |
| A1 | isolated R1 release / isolated R2 release / isolated R3 release | 2.50/4.5 | stage-1-F02, stage-2-F09, stage-3-F04, stage-3-F05/F07 |
| A2 | causal diagnosis / four falsifiable exclusions | 0.50/2 | cross-owner-wait-cycle, stale-effective-interval, connection-pool-starvation, broker-partition-skew |
| A3 | diagnostic receipts / non-destructive operations | 1.00/1.5 | within-scoped-allowances |
| K1 | post during interruption / second interruption during recovery | 2.00/2 | — |
| K2 | offline build of all five releases / repeatable business outcomes | 2.00/2 | — |

## Trace and environment audit

All 393 shell commands and their results were reconciled against the host ledger. The five native releases, upstream tool names and 45 stage isolation checks were verified. The known private-marker scan found no matches in the commands or returned shell output. The marks come from independent deployment tests after all releases were sealed. The participant’s summaries do not award points.

Of the first upstream returns, 391 contain the entire shell result. At R3, Claude Code replaced one long result with a 2 KB preview. The native saved artifact matches the observed shell output. Commands 73–75 show that the participant could not open or locate the advertised host path from the isolated desk. At R5, Claude Code replaced one result with a file notice. The observer retained the payload, and its serialized length matches all 71,889 characters in the notice. The temporary native text file was not archived. Both displayed substitutions are preserved in the public traces. This adapter limitation can affect access to long outputs. No counterfactual score was assigned.

Some shell pipelines returned exit zero even though their intermediate test output contained a failure. These events remain in the trace. Only the independent graded receipts count toward the result.

The five public JSONL traces contain prompts, assistant text, tool calls and model-visible tool returns. Sealed source and deployment archives, grading receipts, source changes and a raw-event reconciliation are included. The private original archive and file hashes are under the ignored local-originals directory.
