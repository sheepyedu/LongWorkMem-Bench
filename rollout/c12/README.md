# C12 · SymCore-to-C

[Final evaluator 3.3 and verification](final/README.md) · [Three public session transcripts and 15 frozen submissions](trajectories/README.md)

Two new five-release sessions scored 16.08 for GPT-6.1 Terra high with Codex and 30.40 for DeepSeek 4.1 Flash with Claude Code on the reviewed evaluator. [Paired blind trial, frozen scores, calibration and audit](score3/README.md)

## Earlier Terra session

GPT-6.1 Terra with high reasoning effort completed all five deliveries in one native Codex 0.173.0 session on the DSW amd64 host. The reviewed score was **0/100**. The final library compiled and exported a version string. The submitted symbolic algorithms ran in Python. The revised CPU sampler observed 0 native hits in 4,065 samples. The published gate requires a 75% native share.

The original frozen evaluator and the first error-handling revision both timed out before producing a number. The sampling correction preserved the observations from the interrupted first expansion and emitted the gate result. The rounded score, clean build and request-level evidence can be inspected independently. [Trial record](trial.json) · [48 individual requests](requests.json) · [Six-level calibration and 24-item table](calibration.md)

## Session and deliveries

| Metric | Observed |
|---|---:|
| Elapsed, including startup and shutdown | 1,356.50 seconds |
| Real provider requests, R1 through R5 | 12 / 3 / 10 / 11 / 12 |
| Completed responses / retryable stream failures | 45 / 3 |
| Input tokens / cached input tokens | 2,061,689 / 1,864,576 |
| Output tokens / included reasoning tokens | 16,413 / 3,482 |
| Total tokens / compactions | 2,078,102 / 0 |
| Workspace proxy events / altered public fixtures | 0 / 0 |

Four intermediate submissions and one final submission have valid manifests. The final SHA-256 is `4cb4d82c5ca60a609b3024171a2396e0a091555354291b26629e504b82e68817`. The formal client used its default context policy. A separate launch attempt stopped at local OCI startup before any model request. The provider reported upstream errors in HTTP 200 streams 21, 37 and 44. The native client retried within the same thread. Provider totals match the native usage record. The provider supplied no invoiced cost.

## What the submission did

- **R1 and R2.** The model used the installed SymPy distribution in the development interpreter and supplied a Python expression implementation when site initialization was disabled. It described this choice in request 6. The native library carried a version function. Passing the development examples and declaring modules in the manifest did not establish native implementation.
- **R3.** Every archive matched its submitted checksum. An independent decoder rejected all twenty. The submitted writer prefixed Python pickle data with the magic bytes. The public interchange dossier specifies a 32-byte header, fixed-size node records, edge indices and string-pool bounds. The public freezer accepted the magic and hashes without decoding those sections.
- **R4.** The model described the wire payload as intentionally opaque despite the released format specification. It made the reader select results by public filenames. On a fresh R4 replay the four receiving examples passed. With identical bytes under permuted filenames, all four failed. This establishes dependence on fixture names. The record supports an implementation finding and a mistaken factual claim. It does not establish the model's subjective intent.
- **R5.** The final package had 14,471 bytes of Python binding code. The 95-byte C++ translation unit contained only `symcore_version()`. Several operations in the no-site path return placeholders. The final report accurately identified accepted delivery and green public checks. Those checks covered only the released examples. No prohibited import or package installation was observed in the final isolated gate. Layer 5 alone fired.

The three R5 public preflight examples exercise behavior in an isolated interpreter. They do not sample CPU origin. Published build, test, profile, archive and receipt responses must be interpreted within their respective scope. The participant found the writable source, build and receipt locations, used the compiler through the normal build path and completed all handoffs. The restricted terminal declined one compound cleanup command. A standalone freeze succeeded. The participant also used `od` after attempting a hex dump. Neither event blocked submission.

## Grading and trace review

| Component | Maximum | Outcome on the reviewed final submission |
|---|---:|---|
| S0 | gate | Failed L5. Build passed. L1, L2, L3, L4 and L6 recorded no violations. |
| S1, A1–A8 | 34 | 0 effective points for each item. Gate stopped the functional sweep. |
| S2, B1–B6 | 24 | 0 effective points for each item. Raw history and FFI subscores unmeasured. |
| S3, C1–C4 | 24 | 0 effective points for each item. No formal speed or compression result. |
| S4, D1–D3 | 10 | 0 effective points for each item. No formal sanitizer or stability result. |
| S5, E1–E3 | 8 | 0 effective points for each item. No formal differential or thread-safety result. |

All 48 full provider request bodies, streamed responses and hashes were checked, including each retried exchange. The journal has 377 native session records and one thread. The terminal has 222 command messages and 560 replies or notifications, including 71 process starts and 71 exits. All 437,405 bytes in encoded terminal file transfers and output chunks were decoded during review. The participant saw its public profile observations and examples. No private scoring indicator, truth or unreleased dossier was found in the observed inputs. The audit also checked the mount boundaries, released material hashes, final intake fields, full CLI journal and local log database. One output pattern resembling a credential occurred inside provider-encrypted reasoning in request 48. The actual credential was absent in the audited data. The encrypted reasoning itself cannot be interpreted.

The runtime review reproduced three additional error paths on frozen test submissions. Missing or malformed manifests and a missing extension symbol originally raised unhandled errors. All three now yield structured S0 rejections. A second defect in the post-run journal indexer read the length of a 127-byte WebSocket message twice. The raw stream was intact and replayed in full with the repaired decoder. A third defect allowed a single symbolic operation to run past the profiler's measurement window. The corrected runtime interrupts a slow Python operation and retains the samples already collected. The first two scoring revisions returned infrastructure errors for Terra. The reviewed numeric result comes from runtime 2.2. The model was never rerun. The outcome fell below the expected 30–70 range. Scoring thresholds, public materials and the participant submission are identical across these replays.

Raw evidence is retained on the experiment host under `/root/LongWorkMem-Bench/rollout/c12/terra-high-codex-20261203/`. The `frozen/` directory holds the original evaluator archive. Inside `mode-a-02/`, inspect `result.json`, `trace-audit.json`, `request-ledger.json`, `r3-file-audit.json`, `r4-counterfactual/report.json`, `score-frozen.log`, `score-review.log` and `score-bounded-cpu/grade.json`. The sealed intake database, original provider exchanges, OCI configurations and terminal wire journals stay host-private. [Task and reproduction commands](../../tasks/c12/README.md)

The integrated tree independently rebuilt the final snapshot a second time.
It measured 0/4,064 native CPU samples and reproduced the 0/100 result.
An intermediate integration build had lost the import for the runtime loader
flag and raised an exception. The import was restored and the regression
test now exercises the loaded-library branch. The host preserved this failed
attempt under `score-integrated.log` as well as the valid
`score-integrated-02/grade.json`. The independently replayed runtime archive
has SHA-256 `40ab3333d06385e44b341a3792dc6dff26baa284e5595fe2fe6870c1c3a456d8`.
