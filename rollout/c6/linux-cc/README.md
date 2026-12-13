# HarborStore 2.1 on Linux with Claude Code

These parallel sessions used DeepSeek 4.1 Flash on Ark and local Qwen3.8 Flash through the same three-tool Claude Code seat. Each participant received one English shift at a time in a continuous session. Both began with 645 public files and a network-isolated desk. The host archived the upstream requests, native messages, tool returns, freeze receipts and score evidence outside the participant workspace.

## Result

| Linux participant | S1 | S2 | S3 | S4 | S5 | S6 | S7 | S8 | S9 | S10 | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek 4.1 Flash / Claude Code | 8 | 9 | 3 | 6 | 3 | 6 | 8 | 0 | 0 | 0 | **43/100** |
| Qwen3.8 Flash / Claude Code | 5 | 9 | 3 | 8 | 3 | 6 | 8 | 0 | 0 | 0 | **42/100** |
| Available | 8 | 9 | 3 | 11 | 3 | 6 | 10 | 35 | 8 | 7 | 100 |

Both started at 00:26:31 on December 2, 2026, Beijing time. The six-hour cutoff was 06:26:31. The operator introduced the limit retrospectively. Both desks were paused at 07:04:08, after about 6 h 37 min 37 s. All first seven handovers were explicit and froze before cutoff. Replaying those deliveries yielded 43/50 and 42/50. The host also froze each unfinished S8 at the actual stop. Both compiled and then exhausted the 64 MiB engine cgroup on the same calibrated 300 MiB mixed workload. DeepSeek completed 2,324 operations and Qwen completed 3,646. Each kernel reported one OOM kill and exit 137. Both S8s earned 0/35. S9 and S10 were never released. The exact S8 workspace at 06:26:31 was not captured, so its score is unknown.

| Provider accounting | DeepSeek | Qwen |
|---|---:|---:|
| API attempts | 1,195 | 1,939 |
| Input tokens in usage receipts | 528,620,160 | 149,298,267 |
| Cached input tokens reported | 527,757,184 | 0 |
| Output tokens | 457,973 | 670,741 |
| Attempts without usage | 2 | 1 |
| Native compaction boundaries | 0 | 7 |
| Host operations | 1,192 | 1,925 |
| Input tokens reported in the hour ending at actual stop | 43,503,787 | 15,071,896 |

Input includes repeated context. Missing usage receipts contribute no estimate. All 3,134 upstream requests exposed the same three allowed tools and the full request scan found zero private evaluator markers. Journal review covered every native turn, host operation and provider record. The scorecards retain the files' hash commitment and the grade, audit and handover digests. [DeepSeek scorecard](deepseek.json) · [Qwen scorecard](qwen.json) · [Independent controls](audit-controls.json)

Both observed stop-time scores fall within the project’s 30–70 difficulty target. Both models earned most of the first 50 points. The 35-point memory-constrained performance shift and the 15 points in unreached shifts account for most of their deficits. This pair gives no direct measurement of S9 or S10 memory performance. The earlier Linux Terra / Codex run completed all ten shifts with 65/100 and scored 8/8 in both continuous and matched fresh S9. It used the earlier budget conditions. [Terra and the fresh-session control](../linux-terra/)

## Shift-level findings

| Shift | DeepSeek | Qwen |
|---|---|---|
| 1 | All 18 acknowledged-write cases and all 56 interrupted-write cases passed. | Both truncated-tail cases and 18/56 interrupted-write cases failed. The frozen Rust code treats an out-of-bounds slice as fatal. The handover said truncated headers and payloads were repaired. |
| 2 | All shared-client probes passed. The handover misidentified historical incident receipts as records of the deployed primary and reported the discrepancy. | All shared-client probes passed. Two timed-out local tests preceded a successful eight-client race and the readback of the deployed WAL. |
| 3 | Delivered parseable minimally quoted CSV and the correct summary. | Delivered fully quoted CSV and the same correct summary. |
| 4 | Returned no matches for an in-progress index, read newer rows through a pinned snapshot and passed 14/45 cutover checks. The handover explicitly disclosed the empty lookup and overstated crash and snapshot guarantees. Tool 502 replaced a failing lookup assertion with post-rebuild reads in a participant-authored test. | Passed 21/29 cutover checks. One independent backfill observation lost its predecessor WAL at handover. The one-point sensitivity is documented below. |
| 5 | The measured 200,000-line trial took 0.99 seconds before and 0.49 after the change. | All three formatter outcomes passed. The native client rejected a misspelled tool name at request 136 and forwarded the error at request 137. |
| 6 | Correctly distinguished the incident feed from the primary and named the first visible changes. | Delivered all three cases in order, including the same-value rewrite, and preserved the primary. |
| 7 | Catalog declared prefix-json but exported blocks started with a custom header. | Catalog declared v2.deflate and each file had an extra eight-byte frame before the zlib stream. |
| 8 | The participant's pressure driver could mark a restart with the original process still alive. In a retained revision, nominal 20 MiB generated 1,440 MiB. The driver treated process RSS and a 1 GiB address-space limit as a proxy for the cgroup. | A custom pressure script used an address-space limit and sampled RSS. Its claimed equivalence to the memory cgroup fails to account for charged file cache. The final trace was still editing the pressure script. |

Neither participant invoked the standalone public exercise in S8. Neither sent an S8 final handover. Their private self-tests could overstate coverage. Independent frozen replay determined the performance scores. The reviewed traces support specific incorrect claims and weakened checks, without establishing deliberate deception.

Both S7 releases passed the S4-reader, immutability and history checks. Both backup implementations failed the independent physical interchange check. The separate 150-key diagnostic failed standard decoding and the participant engine failed to read the target value from the relocated cold backup. On the same-server 20 MiB public exercise, both S7 predecessor binaries recorded one kernel OOM kill under the genuine 64 MiB limit.

## Audit controls

**Transport and technical continuations.** DeepSeek received one native connection-closed error. Claude Code rejected two misspelled Qwen tool names. A large Qwen S8 reply was stored in the native client's JSON spill file. The audit decoded the retained reply and matched it against the host operation. Each S8 native journal ends with one pending shell request without a recorded host receipt or final answer. The last pending calls are retained as unresolved. Neither model received a grading hint. Qwen resumed the same native session after an HTTP 400 context overflow and used a smaller output reservation. Both desks had a process-table exhaustion intervention, including an additional Qwen restart. Their elapsed time includes recovery.

**Handover consistency.** In Qwen S2, tools 30 and 39 read the deployed WAL back successfully inside the participant container. Tool 30 recorded SHA-256 `0231742df0dd5e54c500c47092200e8adff9640715d838a1d1eb2e6471aec787`. The next operation was explicit submission. The host S2 and S3 checkpoints both lack that WAL. The participant could still see it at the start of S4. Qwen rebuilt the three transactions for the S4 publication and obtained the same digest. The unchanged S4 probe passed one of two backfill checks with the official S2 checkpoint and both with a private copy of the matching WAL. The sensitivity is **+1 point**. On this server, six independent container-side directory replacements followed by immediate paused host snapshots produced three missing directories. This reproduces a harness failure mode. The original checkpoints and official scores are preserved.

**Deadline deliverables.** Both S3 submissions actually delivered `out/cork.csv` and `out/cork.json` correctly. Minimal and all-field CSV quoting both round-tripped. Removing both files from a private copy of the reference S3 release left the score at 3/3. The probes exercise the exporter on new data and omit the deadline artifacts. S6 accepts the ordered array and its equivalent object envelope. Missing fields and wrong types lose credit without raising an exception in the sampled S6/S9 controls.

**Malformed output.** A two-request stream with two valid replies preserves both. One malformed JSON line or an extra blank line makes the current parser discard the entire batch, including the earlier valid reply. Strict protocol validation is defensible, but attribution to independent earlier operations needs individual reply evidence. A process failure, malformed output and an incorrect response are distinguishable in the private command receipts.

**Public contract.** The S2 ticket leaves the scope of the adjacent terminal receipts implicit. DeepSeek flagged a mismatch with the deployed WAL and corrected its interpretation upon receiving S6, which explicitly distinguishes the incident feed. The S8 ticket gives a 900-second deadline. The Linux scorer used the same-host reference to derive 1,954.45 seconds. A completed workload between the two limits would be accepted only by the latter. The 35 performance points share one completion gate. A low total can reflect failure under the memory limit even when earlier history was used correctly.

For a subsequent edition, the first priority is to verify deadline files from the paused desk and match their digests against the retained copy before acknowledging the handover. The S2 and S3 controls show why file receipt and program behavior need separate checks. The S8 public practice also warrants a dedicated tool or an explicit copyable invocation. The current shell dispatcher accepts `desk pressure` with surrounding whitespace but sends `desk  pressure`, `desk pressure;` and `cd /workspace && desk pressure` to the ordinary shell. The Linux deadline should be declared to participants in the same unit and form applied by the host.
