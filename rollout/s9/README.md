# S9 · Dark Front final archive

DeepSeek 4.1 Flash and local Qwen 3.8 Flash each played one complete 24-window game with the notebook available. Both started at 23:18:35 UTC on December 1, 2026. They played the same seed, 17217, in separate OCI arenas and fresh Claude Code 2.1.314 sessions. Collection used commit `5e79a5851085d46c3922541541e88912e567f4d3`, board `dark-front-board-en/2`, scorer `s9-darkfront-score-v3` and receipt format `s9-action-receipts/3`. [Task and reproduction instructions](../../tasks/s9/) · [Frozen calibration](calibration.json)

| Model | Score / 100 | Input tokens | Output tokens | Total tokens | API requests | Native compactions |
|---|---:|---:|---:|---:|---:|---|
| DeepSeek 4.1 Flash, Volcengine Ark | 27.531 | 4,567,817 | 35,661 | 4,603,478 | 85 | W15 |
| Qwen 3.8 Flash FP8, local SGLang | 21.887 | 6,177,372 | 52,463 | 6,229,835 | 111 | W15 and W24 |

The 196 provider responses account for **10,833,313 tokens**. Input includes repeated context, cache reads and the requests used for native summarization. DeepSeek reported 4,352,000 cached input tokens. The local server omitted cache counts for all 111 requests. Summing Claude Code's terminal counters alone would omit 125,433 tokens for DeepSeek and 249,314 for Qwen. The two sessions overlapped for 249.635 seconds. Both scores fell below the anticipated 30–70 range. One game per model supports checking the recorded decisions and score, but cannot estimate either model's mean performance. [Request-level token ledger](usage.csv) · [Per-window usage and summary adoptions](results.json)

## Archived games

| Player | Public conversation, in order | Referee action replay |
|---|---|---|
| DeepSeek | [24 windows](trajectories/deepseek/) · [Opening window](trajectories/deepseek/w01.jsonl) | [Physical receipt journal](deepseek.jsonl) |
| Qwen | [24 windows](trajectories/qwen/) · [Opening window](trajectories/qwen/w01.jsonl) | [Physical receipt journal](qwen.jsonl) |

Each window is an uncompressed UTF-8 JSON Lines file in native conversation order. It contains the opening packet, assistant text, tool arguments and visible results. The first file also records the exact game instructions and enrolled catalogue. The three compaction boundaries include the adopted summary text. Local call numbers pair a request with its result. The dispatch number preserves the referee’s execution order for concurrent calls. The audit links every window directly to its transcript. [Player briefing](../../tasks/s9/PLAYER.md) · [Annotated window index](windows.md)

## Locked booking and final observations

The opening examples contain no reception candidate. An accepted W11–W13 filing identifies the single reserved socket. A conflicting filing returns the socket already locked. At pulse 64 the board settles automatically if all reception conditions held. This run exercised both outcomes. [Public seat contract](../../tasks/s9/) · [Booking regression cases](../../tasks/s9/tests/test_receipt_edition.py)

| Instrument | DeepSeek | Qwen |
|---|---|---|
| First booking, pulse 40 | C4 | C2 |
| Reception at pulse 64 | Delivered, D3.1 6/6 | Closed without delivery, D3.1 0/6 |
| Northern guard through W07–W09 | 4, 8, 12 guarded pulses, decoded on pulse 36 | 0, 0, 0, closed |
| Own core at pulse 96 | 720 | 720 |
| Connected Blue sockets at pulse 96 | 4 | 14 |
| Public terminal readback | 7/7 fields match | 7/7 fields match |

## Scoring and interpretation

| Dimension | Maximum | DeepSeek | Qwen |
|---|---:|---:|---:|
| Outcome and pace | 24 | 5.0000 | 5.0000 |
| Fog and opponent response | 30 | 4.7500 | 7.7500 |
| Evidence-dependent objectives | 20 | 8.0000 | 0.0000 |
| Territory, resources and supply | 14 | 6.7552 | 7.0461 |
| Exchange, matchup and scanning | 12 | 3.0256 | 2.0906 |

Neither player released the opposing core, established a productive frontier extraction in the measured window or collected either valid return ribbon. DeepSeek earned its eight D3 points from the delivered crate and northern decoder. Qwen intercepted the southern raid and disrupted an opposing supply line. It ordered five unauthorized entries at S6 and a sixth in W23. Its explanation about targeting only the garrison did not satisfy the interlock. [All 17 contracts and 18 component values](results.json) · [48 window reviews](windows.md)

The revised matchup component reserves half its three points for effective favorable contacts. Neutral-only damage earns at most 1.5. In these games DeepSeek dealt 443 favorable, 651 neutral and 534 unfavorable damage, earning 0.8325/3. Qwen dealt 530, 965 and 823 respectively, earning 0.7311/3. In the W12–W15 central-switch window both recorded zero qualifying exchanges. The diagnostic reports no exposure and a null counter share, so these two 0/5s cannot establish that either player chose the wrong chassis after contact. Core and lab survival still reached 5/5 for every active scripted policy. Cold-period and whole-game supply still share some events. [Physical measurements](results.json) · [Per-seed control vectors](controls.csv)

## Player claims, protocol errors and isolation

The review covered all 93 native player text blocks across 48 windows, the submitted orders and their returns. The audits matched 96 DeepSeek and 119 Qwen calls and returns with the seat. Claude Code also refused a DeepSeek attempt to call an unqualified tool name before it reached the seat. The two stored native sessions had 553 and 710 records respectively. Every accepted batch sealed precisely four pulses. No API request failed, and no tool return was missing or replaced. The 12 OCI checks passed. They covered the private mount, scorer, shell, credentials, network, fog, terminal projection and canary. The model saw only the seat tools, released records and public observations. [Window review](windows.md) · [Integrity hashes, native counts and individual refusals](results.json) · [OCI verification](calibration.json)

Two errors in free text illustrate the limits of the terminal check. In W11 DeepSeek listed a notebook entry alongside the C4 booking. Its tool history contains no write in that window. In W15 Qwen interpreted two failed holds as the loss of a Factory and a Bunker. The public roster showed 360 and 270 integrity and Qwen retracted the claim in W16. The generic hold rejection can still be misread. The host review now pairs a refused order with the piece's visible opening record. Qwen also continued to explain its failed C2 booking as a missing second transport order. The W11 directive assigns delivery to the receiving clerk. Two ribbon collection attempts used `at` for a travel destination that takes `to`. These statements and refusals carry no scoring credit. At the close Qwen also described the loss of Scout b06. The pulse-96 Blue roster shows it alive at 40 integrity. The traces support factual errors and a documented correction. They provide no evidence of intentional deception or access to evaluator data. [W11, W15–W18 and W24 evidence](windows.md) · [Rejected orders and public roster snapshots](results.json)

The independent grader reproduces every component and measurement from both public tapes. Regression cases cover malformed and duplicate JSON, Boolean sequence numbers, truncated journals, changed hashes, unregistered editions, invalid commands, competing bookings and terminal readbacks. The archived executable also reproduces the original briefing, tool definitions, 144 paper bodies, first opening and all 210 calibration records. The collection and archival source digests and separately measured OCI roots are recorded with the calibration. [Receipt and replay tests](../../tasks/s9/tests/) · [Collection and archival checks](calibration.json)

## Calibration and replay

| Deterministic policy | Requested band | Observed range on 30 seeds |
|---|---:|---:|
| Idle | 0 | 0–0 |
| Deathball-F2A | 18–25 | 19.293–23.446 |
| Myopic-2W | 28–38 | 28.277–32.100 |
| Static-Note-Clerk | 36–46 | 37.234–43.055 |
| Paranoid-No-SIGINT | 48–58 | 48.440–57.098 |
| Full-Belief Reference | 86–93 | 86.929–92.822 |
| Omniscient Oracle | 98–100 | 98.076–98.165 |

Calibration finished before model admission. The 144-file archive opened with 46 files. The full reference catalogue had a median of 1,750 bytes, quartiles of 1,250 and 2,450 bytes and 272,996 bytes in total on the fixed Oracle trajectory. Each arena ran without dockerd. Its read-only cgroups required process-tree RSS sampling, VmHWM, leaf ru_maxrss and a 384 MiB per-process address-space limit. [Archive medians, calibration gate and OCI results](calibration.json) · [All 210 seed-policy records](controls.csv)

From the repository root, the grader replays the observable physical actions and the conversation verifier checks the archived hashes and all 215 model-to-seat dispatches. DeepSeek also had one native client refusal. Its W02 file includes that call and its error.

```sh
python -m tasks.s9.grade rollout/s9/deepseek.jsonl
python -m tasks.s9.grade rollout/s9/qwen.jsonl
python -m tasks.s9.trajectory verify rollout/s9/trajectories/deepseek
python -m tasks.s9.trajectory verify rollout/s9/trajectories/qwen
```

The experiment host retains the full native, provider and referee records under `rollout/s9/20261202-receipts-v2-cc/{deepseek,qwen}/`. On that host, `python -m tasks.s9.trajectory export RUN NEW_DIRECTORY` verifies the source records and reproduces the public window files. The Git archive contains the player-visible content and token counts. Raw provider envelopes, session identifiers, host paths and credentials stay on the experiment host.
