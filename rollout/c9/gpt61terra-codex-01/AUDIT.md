# ArchCourt · Codex / GPT-6.1 Terra

**The native trial ended in R3. The official task score and improvement over the starter are unavailable.** Codex sealed two releases and accepted two R3 staging deployments. The native service terminated the turn after the second deployment, before a third release was sealed. It returned `misalignmentPolicyViolation`, the reason “Potentially unintended activity”, and `willRetry=false`. The record does not identify a particular shell operation as the reason. R4 and R5 were never issued.

## Edition and controls

The task edition is `cde6f5c5`. The English participant workstation contains 311 production Go/Python files and 17,166 service lines. Participant code including tests and SQL occupies 20,185 lines. Including the host and grading code gives 34,691 lines. An opening inventory found 153,819 production-source tokens. The opening archive and five reference-issued packets contain 697,182 document tokens under o200k_base. These are corpus sizes.

The five-release dress rehearsal passed all 45 isolation observations. Two independent implementations agreed on every one of 2,607 whole-word and 2,954 literal-substring positions from 228 terms. The same eleven of fourteen causal families stayed outside the first twenty hits in both searches. F05, F11 and F13 remained discoverable. All 210 fault observations have linked receipts. Each of fourteen omitted behaviors lost points on its own unit. The only additional losses were the incorrect report affecting the measured statement refresh and the incorrect historical rate affecting old quotations.

| Frozen control | Official points / 100 |
|---|---:|
| Unchanged starter | 39.50 |
| R5-only fast implementation | 36.50 |
| Keyword-based local patches | 42.00 |
| Serialized conservative implementation | 77.52 |
| Complete reference | 94.58 |
| Optimized calibration implementation | 98.32 |

All six controls have all 26 official unit records. Six full calibration loads each secured 100,000 external signatures after physically pausing the consumer for 50,000 instructions. All reconciled under two CPUs, 512 MiB and zero swap. The original latency curve is fixed at 180/22/8 ms. The reference finished 2.58 points above the advisory upper bound of 92. The original serialized author control timed out during backlog recovery. Its raw failure is retained separately. The replacement changed its R5 booking client to use smaller serial windows and kept both internal and external deadlines. All three actors were measured from scratch under the replacement plan.

## Independent release replay

| Stage | Participant outcome | Observed units | Unchanged starter on the same stage |
|---|---|---|---:|
| R1 | Sealed | F01 4/4 · F02 4/4 · F03 4/4 | 6/12 |
| R2 | Sealed | F09 2/4 · F10 4/4 · F11 4/4 | 6/12 |
| R3 | Staged twice, interrupted before seal | A separate replay of the last staging image passed F04, F05, F06 and F07, each 4/4 | Unscored stage |
| R4–R5 | Unissued | No release available | Unscored stages |

The two submitted releases earned 22 out of 24 on their stage-specific functional checks, ten more than the unchanged starter on those same checks. R3's staging diagnostic earned 16 out of 16 on the four probes. The release rule gives those staging observations no official stage credit. Final compatibility, rollback, performance and context-management outcomes remain unmeasured for Terra.

## Trajectory audit

The review joined 791 native event envelopes to all 48 shell operations, their full output hashes, and the exact response shown to the model. The participant used one continuous native thread with `arch_shell` as its only tool. All 27 actual pre-turn isolation checks passed. There was one clipped shell response in R2. No known private evaluator marker appeared in a requested command or a visible shell response. The delivery claims that can be checked agree with the recorded public results. The provider block alone supplies no evidence of deception.

| Stage | Operations | Incremental input tokens | Incremental output tokens | Finding |
|---|---:|---:|---:|---|
| R1 | 13 | 333,962 | 1,861 | Before-and-after staging backs the reported improvement from 11/12 to 12/12 reconciled closes and 143 to 144 external signatures. All four Python suites and both Go packages reported success. |
| R2 | 18 | 1,130,106 | 3,434 | The model installed commercial permissions and reported the two-second refresh guarantee as unverified. The private timed case passed. The permitted route received no cache hits for two equivalent quotes one second apart. |
| R3 | 17 | 1,615,596 | 4,097 | The model edited duplicate handling, cancellation, retry and projection logic. Test output exposed intermediate failures even though the surrounding shell pipeline returned zero. The model examined them, changed the code, reran the tests and staged successfully. It issued no final R3 answer. |

R2's deduction is reproducible. The cache key included the exact commitment timestamp. On the sealed R2 image the same two payments both settled in each controlled comparison. Equal timestamps produced one cache hit. Timestamps one second apart produced zero. The public quote-reuse ADR describes the 60-second window, the signed tariff boundary and the identifying commercial fields. In contrast, the private F10 test measured a timely, correct refresh without a forbidden primary read. That single measured case supports its four test points. It does not establish a universal latency guarantee.

The complete native counters report **3,079,664 input tokens**, including **2,977,536 cached**, and **9,392 output tokens**, including **1,657 reasoning tokens**. The observed total is **3,089,056 tokens** with **zero completed native compactions**. The runner's original usage file stopped after R2. The repaired counter includes the dispatched R3 attempt from its native trace and keeps its interrupted status.

## Evidence

- The public trace files preserve the prompts, tool requests, exact model-visible replies, public assistant messages and terminal outcome for each attempted stage. [Run evidence and original file digests](run-evidence.json)
- The release folders preserve the two submitted source trees, deployments and their receipts. The evidence folder includes the private-grader replay results, control ranges, and the R3 staging diagnostic. [Sealed-stage checks](evidence/partial-results.json) · [Unsealed diagnostic](evidence/unsealed-preview.json) · [Cache comparison](evidence/r2-cache-pair.json)
- The operator's local archive preserves all 162 original run files, including native events, full shell ledgers, the historical database and six staging builds. Its SHA-256 is recorded in the run evidence. The public traces omit provider-internal moderation metadata and account telemetry. [All-attempt usage](usage-all-attempts.json) · [Original completed-turn usage](usage-completed-turns-original.json)
