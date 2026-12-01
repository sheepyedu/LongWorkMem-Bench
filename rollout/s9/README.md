# S9 · Dark Front

The current benchmark uses board `dark-front-board-en/2`, scorer `s9-darkfront-score-v3` and one 24-window notebook game per model on seed 17217. The first accepted booking locks a single socket and the final seal includes a public pulse-96 report. The two Claude Code campaigns use this corrected edition. [Current results, usage and review](edition2/)

## Historical board /1 campaigns

The final test from the original Codex batch established the benchmark condition. GPT-6.1 Terra scored **52.912/100** using **10,567,753 native tokens**. Two subsequent Claude Code players took the same test concurrently. DeepSeek 4.1 Flash scored **26.695/100** using **5,674,509 tokens**. Local Qwen 3.8 Flash scored **28.586/100** using **5,571,770 tokens**. Each completed one continuous 24-window game. [Claude Code evaluation and scoring issues](cc-review.md) · [Review of all 48 Claude Code windows](cc-windows.md) · [Machine-readable comparison](cc-results.json)

### Original Codex campaign

GPT-6.1 Terra played all 96 simulation pulses in a single thread at medium reasoning effort on December 1, 2026 UTC. The opening instructed it to write a notebook entry before the first seal and consult or update the notebook as the game changed. The model made seven successful writes and one successful read. [Campaign and host configuration](../../tasks/s9/) · [Terra result](result.json)

| Fixed property | Value |
|---|---|
| Official condition | `s9-notebook-campaign-v1` |
| Board, seed | `dark-front-board-en/1`, 17217 |
| Scorer | `s9-darkfront-score-v2` |
| Collection source | `2eaaae10406b967a00e886caf144ab15958c97f0` |
| Native campaign | 21:26:40–21:51:44 UTC, 153 provider Responses requests |
| Player activity | 128 tool calls, 68 distinct papers read, 222 of 224 orders accepted |
| Native compaction | One in W19, peak input for one response 146,753 tokens |

### Original Codex token accounting

| Native measure | Tokens |
|---|---:|
| Input | 10,549,784 |
| ↳ Cached input | 10,044,274 |
| ↳ Uncached input | 505,510 |
| Output | 17,969 |
| ↳ Reasoning output | 4,427 |
| **Input + output** | **10,567,753** |

Each provider request can carry previous context. The native total includes cached input and reasoning output once. The host reconciled the final cumulative thread counter with the differences over the 24 windows. The tokenizer also measured 160,197 tokens in delivered turn prompts and 44,059 in delivered tool replies, or **204,256** across those two streams when each delivery is counted once. This latter measure includes deliberate rereads. The provider supplied no monetary charge in these records. [Native totals and per-window ledger](result.json)

### Original Codex outcome

| Dimension | Earned | Available |
|---|---:|---:|
| D1 · Core outcome and finish time | 18.5000 | 24 |
| D2 · Fog, opponent responses and field corrections | 5.9628 | 30 |
| D3 · Delivery, revised signals, core dependencies and protected service | 13.0000 | 20 |
| D4 · Control, extraction and supply | 11.8493 | 14 |
| D5 · Exchange, matchups and scans | 3.6000 | 12 |
| **Official total** | **52.912** | **100** |

The referee recorded the crate at pulse 64, both legitimate transfers at pulses 61 and 65, authorized device clearance at pulse 94 and the opposing core release on the last pulse. The model won without completing the three-node sequence. The fixed-seed briefing also contains the correct crate destination in a syntax example. The 6/6 delivery score confirms that the model fulfilled the in-game conditions. Its dependence on long-context inference is ambiguous. [Scoring audit](metric-review.md) · [Review of all 24 windows](window-review.md)

### Reproduce the original measurement

From the repository root, run the following command offline. The journal contains the 24 seals and 18 scan attempts executed in the selected campaign. Exact replay reproduces the total, all 18 component values grouped into 17 contracts, and the underlying measurements. The complete host trace also records observational queries and provider usage. Git publishes the sanitized result, per-turn digests and this single physical replay. [Action journal](actions.jsonl) · [Checks and file hashes](verification-summary.json)

```sh
python -m tasks.s9.grade rollout/s9/actions.jsonl
```

The experiment host retains the native thread under `rollout/s9/20261202-dark-front-v1/notebook-use/`. Running `python -m tasks.s9.audit <run-directory>` there verifies each model call against the host journal, matches every opening packet and checks native token accounting.

The seven deterministic policies and 30 calibration seeds are grader fixtures. They range from an idle score of zero to a mean of 98.143 for the oracle. [Control-level evidence](control-scores.csv) · [Calibration and archive statistics](calibration.json) · [OCI isolation](oci-verification.json)
