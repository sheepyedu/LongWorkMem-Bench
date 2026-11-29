# Local Qwen context-window incident

Tracking [issue #1](https://github.com/sheepyedu/LongWorkMem-Bench/issues/1). End-to-end validation is pending.

| Evidence | Observed result |
|---|---|
| Original W1/01, Claude Code turns 1–4 | The result event reports a 200,000-token context window and 32,000 maximum output tokens. |
| W1/01, upstream requests 171–194 | All 24 succeeded with input above 200,000. Request 171 had 200,986 input tokens; request 194 had 229,877 input and 72 output. Native transcripts contained zero compaction boundaries across the attempt. |
| Same session, upstream request 195 | SGLang counted 230,173 input tokens and reserved 32,000 output tokens. The sum exceeded 262,144 by 29. It returned HTTP 400 before generation. |
| Snapshot at 22:27 Beijing | 36 errors of this type: W1 9, W4 8, C1 9, C2 8, S4 2. Each original runner log is identified in the [evidence file](window-failures.json). |

The original isolated Claude Code subprocess received neither an auto-compact-window setting nor an equivalent settings-file value. In CLI 2.1.160 the native compaction decision on this path checks whether the window is explicitly configured. The 200,000-token value in model usage metadata does not cap upstream requests. SGLang checks the translated chat prompt and the requested output reservation together.

## Changes and verification

- The local variance runner now passes an explicit 200,000-token window to the isolated Claude Code process. The endpoint, 32,000-token output reservation, task inputs, public seed and graders remain as recorded. This is an experiment setting.
- For normal recovery, the supervisor waits for the original batch lock. For a live handoff, the predecessor must defer all unclaimed slots; each still-running predecessor occupies one of the eight worker slots until it terminates. It preserves scored slots and stores new attempts under a separate recovery directory. Only original failures matching the recorded window error are automatically eligible. Runtime source revision and compaction window are recorded per new slot.
- S5 uses the same local gateway with a fixed public seed, one persistent session, 24 league deals and 14 review deals. The score is taken after host replay of all 38 terminal receipts. Partial runs have no score.
- The recovery regressions cover the 112-slot schedule, S5 partial progress, archive preservation, repeat launches and exclusion of unrelated failures. All 13 S5 tests passed locally. Both recovery tests passed on the four-GPU host.
- The dashboard shows the compaction policy per slot and separates variance by policy when a task has scored samples under both. Treat pooled variance in a mixed cohort as descriptive only.

### Native client control on the four-GPU host

In a paired local fixture returning the same increasing synthetic token usage, the original configuration ran all 26 turns without compaction (52 messages in the last request). The same CLI with the explicit window emitted an automatic compaction boundary on turn 13 (reported pre-compaction usage 170,023). The summary request had 24 messages; the next work request had four messages and succeeded. This verifies the client mechanism without GPU inference. It is separate from field validation of real SGLang requests and task scores.

At 22:42 Beijing, the live handoff reported eight active sessions including two original sessions, 112 slots and 19 scored. S5/01 was in progress on the local Qwen service, public seed 17217, with HTTP 200 on its first two real requests. The 112-slot snapshot was accepted by the existing dashboard.

The first real S5 session emitted an automatic boundary at turn 22 (167,306 pre-compaction tokens reported by the CLI). In request 323 the model service counted 168,185 input tokens for summarization. Request 324 adopted the returned summary, had 6,238 input tokens, and received HTTP 200. Both the continuation marker and summary text matched. The [sanitized field receipt](s5-live-compaction.json) includes hashes of the full stored requests.

S5/01 completed all 38 deals at 22:53 Beijing. An independent second host replay reproduced the complete grade object, with 39.666666666666664 points. SHA-256 of grade.json is 2eb713c97309ce8260cb72d9853c3d7bac3784269b8fe5e1625cd5b244269908.

Pending: inspect the other repaired sessions and check each task reaches the target sample count. Original zero-score outcomes, incomplete sessions and infrastructure errors must stay distinguishable.
