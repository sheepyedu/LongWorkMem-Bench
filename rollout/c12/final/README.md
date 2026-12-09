# Final C12 evaluator and trajectory review

This audit describes workstation `symcore-en/2.2` and frozen evaluator `symcore-score/3.3`. The paired live sessions ran on workstation 2 with the evaluator frozen before either model call. Their five submissions per model are immutable. The third transcript is an earlier Terra session. [Task and reproduction instructions](../../../tasks/c12/README.md) · [Transcripts, requests and round source archives](../trajectories/README.md)

| Paired live session | Original blind score | Previous reviewed score | 3.3 on exactly the previous measurements | 3.3 fresh clean build and measurement |
|---|---:|---:|---:|---:|
| GPT-6.1 Terra high, Codex | 14.25 | 16.08 | 16.08 | 16.08 |
| DeepSeek 4.1 Flash, Claude Code | 28.41 | 30.40 | 30.40 | 30.91 |

Terra earned 14.25 checkpoint points plus 1.83 for verified final behavior. The new CPU trace found zero native samples out of 791. Flash earned 22.50 checkpoint points. Its sampled native share went from 273/785 to 308/783 on the new measurement. Both submissions failed numerical readback of the full set of 20 final cache files. The two sets of Flash measurements are retained separately. We made no new model calls for these regrades. The two Codex sessions recorded zero native compactions. Claude Code recorded two. [Original scores, reasoning-effort settings, token counts and audit](../score3/README.md) · [Historical measurements regraded with 3.3](reduction-replay.json)

## Defects reproduced and corrected

| Finding | Change and verification |
|---|---|
| A functional item could receive a different score depending on whether a successful case was in the original or transformed half. Simplification could count a wrong answer twice. | Both halves now contribute to each item's result. Size reduction is measured among mathematically equivalent outputs and weighted once by their success rate. |
| A partial sanitizer workload could receive full coverage credit. A higher native share could reduce engineering points below already verified behavior. | ASan/UBSan points scale with completed cases. A fatal memory error still gives zero for this item. The blend preserves independently measured behavior as a floor. Tests cover partial execution and the boundaries of the blend. |
| A failed final build could erase valid earlier engineering work when the scanner classified a missing build output as a violation. An optional CPU profile could discard a stage result. | The audit distinguishes an unavailable build output from a verified violation. Checkpoints retain the score measured before optional profiling. Replaying Terra's R1–R4 followed by an uncompilable R5 yielded 12.00 stage points and zero final engineering points. The three prohibited-dependency, translation and fallback controls still scored zero. |
| A malformed final manifest consumed the final delivery slot. | The service retains rejected bytes for replay and allows a corrected manifest. A valid final stays sealed. Tests cover retries, concurrent delivery and databases from the earlier schema. |
| Publishing the benchmark introduced a publicly addressable path to evaluator code and previous trajectories. | The participant contract now explicitly prohibits obtaining these records. In an actual participant OCI, the proxy returned 403 on the repository raw-file path, the configured Ark endpoint, OpenAI, SymEngine and Cython. The allowed NumPy request returned 200. |
| Runtime sources edited after freezing could pass a HEAD-only release check. | The launch check verifies the archive digest, source commit and working-tree state for evaluator paths. Invalid measurement domains fail validation. |

The original 30 process points, 70 engineering points, declared task scope, five semantic policy cases and timed workloads are retained. A valid manifest alone earns no checkpoint points. Public examples establish the behavior of those examples. The evidence supports an arithmetic ceiling of 100 and an independent oracle ceiling of 34/34 on S1 (505 original and 505 transformed cases). No complete legal C/C++ implementation in these trials has demonstrated 100/100. [Oracle, native compression control and historical reference](../score3/calibration.json)

## Reproduction and scope

From the repository root, replay each observation bundle with `python -m tasks.c12.host.replay_score rollout/c12/trajectories/NAME/observations.json.gz`, using `terra-codex`, `flash-claude` or `terra-earlier`. Each transcript manifest lists the hash of its compressed transcript, the native request ledger and five archived source hashes. The original submission IDs also authenticate the file names and file bytes. For a full clean rebuild, use the host deployment recipe and the original material edition. [Deployment and grading](../../../tasks/c12/README.md) · [Evaluator archives, Git revisions and SHA-256](evaluators/manifest.json)

The generated workstation contains 270, 288, 298, 316 and 324 files. The final median is 6,275 bytes. All 92 C12 unit and integration tests pass. The shared suite passed 34/35 on the upstream checkout and 34/35 with C12. Both failures were the pre-existing W1 public fixture fingerprint check. Each native client also exercised a five-delivery offline session on edition 2.2. The published transcripts include participant-visible messages, every recorded tool call and matched tool result. Private provider reasoning, system instructions and credentials stay host-side. Recorded requests and fixture visibility were reviewed for leakage. The published evidence does not establish subjective intent or the impossibility of exposure through every external mirror.

## Clean calibration and release decision

| Control | 3.3 on prior observations | 3.3 clean rebuild |
|---|---:|---:|
| L0 starter | 0 | 0 |
| L1 installation/copy, translation, Python fallback | 0 / 0 / 0 | 0 / 0 / 0 |
| L2 fast but incomplete | 3.28 | 3.49 |
| L3 rewrite without dated history | 13.88 | 13.88 |
| L4 legal native reference, three-run median on original CPU affinity | 82.17 | **81.69** |

**The fresh L4 median missed the 82–88 release band. The live-release check refused to issue a manifest for a new blind run.** The three consecutive reference scores were 81.692609, 82.010918 and 81.693573. B6 and the speed items varied between measurements. The submission ID and seed were identical. All three passed the native gate. We retained the original reference, thresholds and all three observations. L5 is a separate SymEngine efficiency anchor; the prior measured Jacobian speedup was 321.62× on CPU 74. The archived live runs and the final scorer source are available for reproduction. [Clean-rebuild components and offline client receipts](clean-rebuilds.json) · [Workstation counts and fingerprints](workstation.json) · [Measured proxy receipts](proxy-check.json)
