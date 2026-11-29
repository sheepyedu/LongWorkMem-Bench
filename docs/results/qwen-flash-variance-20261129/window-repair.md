# Local Qwen context-window incident

Tracking [issue #1](https://github.com/sheepyedu/LongWorkMem-Bench/issues/1). End-to-end validation is pending.

| Evidence | Observed result |
|---|---|
| Original W1/01, Claude Code turns 1–4 | The result event reports a 200,000-token context window and 32,000 maximum output tokens. |
| Same session, upstream request 195 | SGLang counted 230,173 input tokens and reserved 32,000 output tokens. The sum exceeded 262,144 by 29. It returned HTTP 400 before generation. |
| Snapshot at 22:27 Beijing | 36 errors of this type: W1 9, W4 8, C1 9, C2 8, S4 2. Each original runner log is identified in the [evidence file](window-failures.json). |

The original isolated Claude Code subprocess received neither an auto-compact-window setting nor an equivalent settings-file value. In CLI 2.1.160 the native compaction decision on this path checks whether the window is explicitly configured. The 200,000-token value in model usage metadata does not cap upstream requests. SGLang checks the translated chat prompt and the requested output reservation together.

## Changes and verification

- The local variance runner now passes an explicit 200,000-token window to the isolated Claude Code process. The endpoint, 32,000-token output reservation, task inputs, public seed and graders remain as recorded. This is an experiment setting.
- The supervisor waits for the original batch lock and runs up to eight English sessions. It preserves scored slots and stores new attempts under a separate recovery directory. Only original failures matching the recorded window error are automatically eligible. Runtime source revision and compaction window are recorded per new slot.
- S5 uses the same local gateway with a fixed public seed, one persistent session, 24 league deals and 14 review deals. The score is taken after host replay of all 38 terminal receipts. Partial runs have no score.
- The two recovery regressions cover the 112-slot schedule, S5 partial progress, archive preservation, repeat launches and exclusion of unrelated failures. All 13 S5 tests passed locally. Both recovery tests passed on the four-GPU host.
- The dashboard shows the compaction policy per slot and separates variance by policy when a task has scored samples under both. Treat pooled variance in a mixed cohort as descriptive only.

Pending field verification: observe native compaction followed by a successful request, inspect the first repaired long session and its grade, then check the final count of usable runs. Original zero-score outcomes, incomplete sessions and infrastructure errors must stay distinguishable.
