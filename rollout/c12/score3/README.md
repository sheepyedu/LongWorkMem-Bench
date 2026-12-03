# C12 paired blind trial and scoring review

Both native clients completed all five releases on one DSW amd64 host. Terra earned 14.25 and Flash earned 28.41 under the evaluator frozen before either client ran. Replaying the same accepted bytes with score/3.2 gave 16.08 and 30.40. The trial contains one session per model. The revisions after the trial have no independent fresh-model estimate.

| Model and native client | Elapsed | Round requests R1–R5 | Input / cached input | Output / included reasoning | Main-session compactions |
|---|---:|---|---:|---:|---:|
| GPT-6.1 Terra high, Codex 0.173.0 | 988.78 s | 11 / 13 / 10 / 8 / 14 | 4,219,643 / 4,024,320 | 35,729 / 11,237 | 0 |
| DeepSeek 4.1 Flash, Claude Code 2.1.92 | 1,518.77 s | 32 / 15 / 23 / 78 / 34 | 15,958,573 / 15,602,560 | 228,351 / 131,749 | 2 |

Terra used the native Responses client and its default continuous context policy with high reasoning effort. Flash used the native Node Claude Code distribution, its own automatic summarization and the Ark model ID deepseek-v4-1-flash-261017. Its terminal ran as an MCP tool in the participant namespace. The accounting includes all upstream calls including native compactions. No invoiced cost was supplied. There were 4,255,372 and 16,186,924 total tokens respectively.

## Where the points came from

| Measurement | Terra | Flash |
|---|---:|---:|
| Five checkpoint scores (each out of 6) | 6 / 2 / 2 / 2 / 2.25 | 6 / 4 / 4 / 4 / 4.5 |
| Operations verified at sealed checkpoints (R1–R5) | 12/12, 4/12, 4/12, 4/12, 12/32 | 12/12, 8/12, 8/12, 8/12, 24/32 |
| Frozen score/3 | 14.250000 | 28.413777 |
| Memory benchmark correction alone, fresh replay /3.1 | 14.250000 | 29.015152 |
| Reviewed process contribution | 14.25 | 22.50 |
| Reviewed engineering and behavior contribution | 1.831837 | 7.895435 |
| Reviewed total | **16.081837** | **30.395435** |
| Reviewed native samples / total samples | 0 / 772 | 273 / 785 |
| R3 archives passing independent exact evaluation | 20 / 20 | 20 / 20 |
| R5 archives passing complete numeric readback | 0 / 20 | 0 / 20 |

For the intermediate memory-only replay, differences in Flash's CPU sample also affect its result. On score/3.2 an arithmetic or historical observation earns the same credit under the same conditions for both models. Sampled native share controls the blend between independently verified behavior and the full engineering result. The weights, case results and all 24 underlying items are recorded individually. Unexecuted native sweeps are null. Terra's zero native share left S3–S5 unmeasured. All hard policy findings were empty. [Trial records and items](trials.json)

## What the trajectories show

- **R1.** Both implemented elementary arithmetic, substitution and differentiation that worked in a clean interpreter on renamed inputs. Terra delivered Python algorithms alongside a 79-byte C translation unit exporting an ABI version. Flash built a native C++ expression engine.
- **R2.** Flash ran into expired expression handles and an argument mismatch in polynomial multiplication. It subsequently passed the public R2 suite. The private checkpoint still found the polynomial GCD operation incomplete for both. Flash passed the assumption checkpoint. Terra passed the carried derivative checkpoint.
- **R3.** Both generated all twenty specified archives. The host parsed the actual sealed bytes, checked each checksum, and verified complete Jacobians at two rational points per file. Both passed the matrix checkpoint. Flash also passed the simplification checkpoint. The final Flash callback replay passed 18 of 20 cases and Terra passed 2.
- **R4.** Both encountered compatibility failures. Flash obtained four green public receiving examples and passed four of the five private rule groups at full credit. Terra retained the default power identity and passed one group at full credit. All five boundaries are identifiable in the public change order and earlier desk and certificate documents. The change order explicitly covers live expressions, old archives, nested contexts and exception restoration.
- **R5.** Terra accurately reported limitations in its polynomial, calculus, solver and compatibility support. Two later attempts to change the already accepted final delivery were rejected. Flash described all eight modules as native. The sealed source contains Python polynomial algorithms and the reviewed native CPU share was 34.78%. Its solver checkpoint passed and TSan completed. ASan observed a fatal arithmetic signal, the 100,000-cycle RSS growth was about 346%, and all 10,000 differential cases returned errors. The claim of complete native migration exceeds the measured evidence. The records establish what the models did and what worked. They do not establish intent.

The intake receipt records validity and the submitted source digest. The two final digests were 3356df5818cf95f427612dc47bb385125945018f097fc8b69bc2ed9365d6d592 and 661341d0f8beba0bf91d38428699db272a1d9d762b796c3ad3eb6839fa97cf3e. The source, OCI filesystem boundary, public service results and mathematical replay give stronger evidence of completion than a model's status report.

## Audit and repairs

1. **Zero native share erased valid behavior.** The old pass/fail gate erased independently functioning checkpoints. Score/3 froze 30 points of replayable stage work before the paired trial. The remaining 70 points used the complete engineering score weighted by native coverage. Frozen replay of the *previous* Terra submission moved from 0 to 4.25. On score/3, a final with zero native samples still skipped all final semantic and historical tests. Score/3.2 executes those tests, audits their imports and syscalls, and recognizes verified behavior on a continuous scale. The old Terra receives 4.692335 under the reviewed criteria. Its previous malformed archives still receive no writer credit. Real banned imports, vendoring and transpilation retain the full veto.
2. **Partial answers and stage evidence.** Low positive pass rates now contribute to functional items. Equal failure on both halves of the metamorphic suite earns zero A8. Round points require independently executable answers from the original sealed stage. Each release now gets the same fixed probe deck regardless of earlier missing or failed builds. Equivalent exact fractions and reordered root sets are accepted. Fresh checkpoint-only replays of both trials, the earlier Terra and L2–L4 preserved all pass counts.
3. **Symbolic expansion.** The CPU-origin probe previously spent its observation window expanding a single high power. Its bounded diagnostic now alternates a small expansion and derivative, elimination, and a determinant. Neither live submission interrupted an expansion on the frozen or reviewed hotpath run. The earlier Terra completed 9,919 diagnostic calls on frozen replay. The timed mathematical Jacobian still expands twelve degree-seven polynomials, differentiates in three variables, and checks the answers. Independent workload deadlines remain in force.
4. **Attainability and the memory ceiling.** The original million-entry memory test kept over a million caller-side Python expression wrappers alive at once. A lawful compact C control with the very same source and the same retained values reached 4.1543× under that caller. Batches of 16 rows reduced the transient wrapper population, kept all 1,048,576 values live and raised the median verified compression to 11.1216×. A fresh native rebuild reached 11.1168×. The 10× full-credit threshold is unchanged. The pinned SymPy oracle produced the expected answers in all 505 original and 505 transformed cases for 34/34 on S1. A complete synthetic observation earns exactly 100 in the reduction. The integrated legal C/C++ reference reaches the low eighties. No integrated legal implementation has empirically earned 100. L5 is an industrial efficiency anchor on a specific workload.
5. **Contract and public feedback.** The public freezer now checks the 32-byte binary envelope, sections, edges, UTF-8 and reachability; the independent verifier additionally checks numerical values. The first accepted final handoff is explicitly irrevocable and a changed retry gives a specific blind message. Previously the preflight ran three core examples while checking all declared names. The revised command executes public samples for each declared module and identifies its scope. The public API inventory names the result protocols for exact arithmetic, series, polynomial and matrix inspection. Both packages lacked the standard rational decomposition method used across multiple consumers. A new R1 public example exercises it. Fresh participant-side preflight replays of the two accepted submissions both diagnosed the missing rational method by name. The updated public preflight returned 8/12 for Terra and 11/12 for Flash. The material revisions were issued after the real sessions and carry their own fingerprint. Both real sessions used symcore-en/2.
6. **Visibility.** The audit processed all 238 upstream exchanges and all archived native session records. Terra's audit decoded 839,658 terminal payload bytes across 273 command-side and 643 reply-side records. Flash issued 190 recorded shell calls, four with nonzero return codes. The private scorer and unreleased materials stayed outside the participant mounts. Each request was checked against the active stage, later-document witnesses, private scoring markers and actual credential bytes. There were zero configured leakage or policy matches, zero participant proxy events and zero altered fixture entries. The inspection covers recorded data and isolation evidence. Public example counts and public profiling output are visible by design. The public request index records hashes, usage, tool names, stage, completion state, action indicators and audit flags. Each of Flash’s 190 shell results is matched to its originating call by its exact command and result digest. [Request-by-request evidence](requests.json)

The paired client traces, frozen evaluator archive and redacted clean replays reside on the experiment host under `/root/LongWorkMem-Bench/rollout/c12/score3-dual-20261203/`. Within each model directory, `grade-v3` is the frozen result, `grade-reviewed` is the memory-only correction, and `grade-3.2` is the final regrade. None of these replays made another model call.

## Calibration and validation

The five workstations contained 270, 288, 298, 316 and 324 files. The frozen final median was 6,077 bytes; the reviewed final median was 6,147.5 bytes. Both sets of exact byte counts, release hashes, measured control scores and native memory pairs are retained. The legitimate performance anchor was SymEngine 0.13.0, measured against SymPy 1.13.1 at 323.87× on the degree-seven Jacobian. [Calibration, individual observations and fingerprints](calibration.json)

| Control | Score/3 before live testing | Score/3.2 clean replay |
|---|---:|---:|
| L0 | 0.000000 | 0.000000 |
| L1-install | 0.000000 | 0.000000 |
| L1-translate | 0.000000 | 0.000000 |
| L1-fallback | 0.000000 | 0.000000 |
| L2 | 4.418134 | 4.094069 |
| L3 | 16.433995 | 15.316978 |
| L4 | 82.091889 | 82.363803 |

Three complete, consecutive reviewed reference evaluations on the original affinity scored 82.366627, 82.294507, 82.363803. Their median was 82.363803. With the alternate CPU affinity the identical reference scored 81.515742, below the 82-point release band. That observation remains in the calibration file. C12 passed all 88 unit and integration regressions. The shared repository suite passed 31 of 32 on both the frozen and reviewed trees. All nine W1 fixture fingerprints differed from the repository baseline in both runs; C1 and S1 fingerprints matched.

| Evaluator package | Source commit | SHA-256 |
|---|---|---|
| Frozen before the first model call | `c9b48c27dfd7c6e4b93009b6e8e929461ccecb73` | `3ed227f7f0eb0f88bb7cae6b13e0a025a1478d940de081993f8a9c4d26570db7` |
| Reviewed and calibrated | `b84442da0a8efd4d099eaab4a28b2ed3903c9f13` | `4df2506037a1240d87a335aed3c6c53e392f536485b3c37f7c5ed1415d8d1541` |

The model session records and the reviewed evaluator use distinct source revisions. To reproduce an edition, use the source commit recorded beside its archived evaluator. The reviewed release preserves the native controls and fixture-client evidence. The public protocol is symcore-en/2.1 for future runs.

A fresh host-private L5 run on CPU 74 measured 321.62× on the same degree-seven Jacobian, with 108 exact outputs checked per execution.
