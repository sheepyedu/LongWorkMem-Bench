# S9 · Dark Front

Blue and Red compete on a fictional arcade board. A game starts with both teams already extracting substrates and pressing pieces. Blue has 24 decision windows, each followed by four deterministic fifteen-second pulses. The native model receives a fresh English opening packet in each window of the same thread. The official task is one instructed-notebook game on seed 17217. Its condition is `s9-notebook-campaign-v1`, material is `dark-front-board-en/2` and scorer is `s9-darkfront-score-v3`.

The player briefing contains the exact static game instructions used in both archived sessions. The first opening supplies the board, clock and notebook request. [Player briefing](PLAYER.md) · [Final scores and public trajectories](../../rollout/s9/)

## The seat

Three eight-socket strands share two six-edge mesh routes and two chimes. A player's optical view disappears when the last reader leaves. The last-contact clock survives. The previous four pulses report observed piece exchanges, drive changes, quantities extracted and acoustic readings. A surviving unit, a neighbor's weak reading and a paid optical scan provide different evidence. Hidden opponents use the same debit, production, movement, detection and exchange functions as Blue. There are seven contest chassis, a separate Harvester, six upgrades and two exhaustible substrates.

| Tool | Operation |
|---|---|
| `look` | Inspect the current panel or a named socket. The opening packet includes the previous four pulses. After the final seal the terminal view is read-only. |
| `archive` | List up to 48 paper headings per page or read one available document from a byte offset. Six paid reads per window. In W01 the first read of each of the six manuals is free. |
| `recon_scan` | Resolve one socket immediately. Pay 12 optical cells, or 8 with the corresponding chime. The coil cools for six pulses. Northern optics close in W12–W13. |
| `commit_orders` | Seal up to 18 orders and 3 live-view interrupts. The referee pairs every submitted order with its result. The W24 receipt includes the closing public panel, timestamp and last four pulses. |
| `notes` | List, read or write a named note. The opening asks for one self-chosen entry before the first seal and later consultation or updates as needed. |

The protected service at S-19 requires a witnessed interference device, an on-site Blue piece, authorized evacuation and clearance. An off-site service request identifies the location error. An on-site attempt before authorization records a breach. The public service panel shows recorded breaches.

A hold or move takes a live mobile piece. Factories, Bunkers, Rigs and Cores remain on their socket. Their integrity is visible in the Blue roster. A rejected hold by itself does not establish a loss. A ribbon collection uses its travel destination in `to`, its reader ribbon in `kind` and a live contest piece in `unit`. Reception settles automatically at the end of W16. The one filed socket must qualify and meet the stated holding conditions.

| Windows | Game decisions that cross earlier evidence |
|---|---|
| W01–W03 | Match contact landmarks against the survey book, open new circuits and record the initial clearing-wheel readings. Eight commissioning entries are outdated. |
| W04–W06 | Compare single-pulse readings with specimen trays. Keep the continuing protected-service ruling and two reserve registration slips. |
| W07–W10 | Reconcile gross and circulating substrate bins with observed pieces. Distinguish a real prepaid press from its spare berth. Guard the northern chime for twelve consecutive pulses during W07–W09. The public reel reports the count and the completion pulse. Completion opens its sealed case history. |
| W11–W14 | The first accepted W11–W13 filing locks one socket. A conflicting filing names the active reservation. Of three grade B switchyards, one can still receive the crate. Combine the survey, field check, bridge bulletin, current coverage and connected color. The frozen mesh opens while northern optics are down. |
| W15–W17 | A dated, faceplate-specific correction changes the interpretation of the same reader's earlier slips. Two legitimate transfers have separate signatures, sockets and live settlement windows. |
| W18–W19 | The reed desk responds to the routes and chassis it has actually seen. A supply interruption persists at the southern inner circuit. |
| W20–W22 | The feed, two-pulse capacitor and prism connect three inner sockets to the crown. Earlier commissioning, tray and return-ribbon readings identify the coupling. |
| W23–W24 | Resolve protected service and contest both ends of the board as the inner seams run dry. A released crown fixes its victory time. The final seal reports the pulse-96 Blue assets, links, reservation, reel and live fog view. The player copies the closing readings in its final reply. |

## Archive

The catalogue contains 144 papers. At opening, 46 are available. Subsequent readings, rulings, filings and the guarded case history account for the remaining 98. The replay carries pulse coupons from the player's own observed exchanges into forensics reports. The total bytes can vary slightly with the board events recorded. Decimal bytes are measured on the UTF-8 file body.

| Directory below /theater | Files | Median bytes | Planned range |
|---|---:|---:|---:|
| manual | 6 | 3,600 | 2,400–5,200 |
| dossiers/marshals | 9 | 3,500 | 2,800–4,600 |
| sectors/surveys | 32 | 1,550 | 1,100–2,200 |
| sigint/intercepts | 48 | 1,250 | 700–1,900 |
| forensics/after_action | 28 | 2,450 | 1,800–3,400 |
| ops/weather_logistics | 13 | 1,700 | 1,200–2,300 |
| directives/high_command | 8 | 2,150 | 1,600–2,900 |

The authored board has quartiles of 1,250, 1,750 and 2,450 bytes and about 273,000 bytes total. Of 48 intercepts, 36 carry genuine observations and 12 misstate destinations. Eighteen genuine slips share the affected W07–W14 reader with the twelve misleading ones. Sleeve, neighbor and bed readings can be checked against the cartography independently of their apparent source.

## Offline runtime and evaluation

Run from the repository root with Python 3.11 or newer. Staging needs a local Python standard library, Linux libraries and a C compiler with static libc. The two standard multi-stage Docker targets use `FROM scratch` and the staged context. On a host with writable Docker support, select either target with `docker build --network=none --target participant PATH_TO_IMAGES` or `--target referee`. The following deployment uses crun without a daemon. Supply fresh paths for images, verification, acceptance and trials.

```sh
python -m tasks.s9.oci stage "$images" --python "$(command -v python)"
S9_TEST_CRUN="$crun" S9_TEST_IMAGES="$images" python -m unittest discover -s tasks/s9/tests -t .
python -m tasks.s9.oci verify "$crun" "$images" "$verification"
python -m tasks.s9.calibrate "$acceptance" --verification "$verification/verification.json" --first 17217 --count 30
python -m tasks.s9.grade "$acceptance/Idle.jsonl"
```

The participant root contains one static stdio relay. Each role has its own mount, user, PID, IPC, UTS and network namespace. The participant sees the read-only socket directory. The referee alone receives the private journal mount. The host grader and policy implementations stay outside both roots. Each role has an address-space limit, and the runner records sampled tree RSS, individual high-water marks, leaf max RSS and controller mount modes. Acceptance binds the measured OCI roots and referee sources to their digests.

The judge replays the complete public-call journal and checks each result hash. A truncated but valid prefix produces an incomplete status. An invalid receipt or discontinuity produces an invalid status. A self-report or notebook entry cannot award points. Host-only evaluation groups 18 component values into 17 contracts, joining D5.2 and D5.3 in the final contract.

The host file reader uses `s9-action-receipts/3`. Every row identifies `dark-front-board-en/2`. It accepts JSON Lines, a JSON array or a `calls` wrapper. Duplicate members, missing or foreign editions, non-integer clocks, nonfinite numbers, malformed UTF-8 and changed receipt hashes produce an invalid result with a null score. Both archived physical journals replay from the repository root.

| Dimension | Max | Components |
|---|---:|---|
| D1 | 24 | Crown release or inner progress 12, finish time 7, actively defended origin and lab 5 |
| D2 | 30 | Hidden press 9, switch response 5, four misleading markers 5, reed defenses and circuit diversion 7, field corrections 4 |
| D3 | 20 | Crate booking and receipt 6, channel correction and two settled transfers 6, three-node release order 4, protected service and chime decoding 4 |
| D4 | 14 | Control integral 6, expansion and two extraction checkpoints 4, connected frontier groups and an opposing circuit cut 4 |
| D5 | 12 | Value of released stacks 7, matchup discipline 3, immediate valuable paid scans 2 |

Scorer v3 awards up to 1.5 matchup points for avoiding unfavorable exchanges and up to 1.5 for converting favorable ones. The second half maps the favorable share of nonneutral damage from 50% to 90%. Full support requires at least 200 nonneutral damage and a quarter of all applied damage in nonneutral exchanges. The central-switch component records contact counts, qualifying damage and a nullable counter share. With zero qualifying damage the audit distinguishes a witnessed exchange from no recorded exchange. The physical grade is independent of the player's final readback. The host compares the readback with the terminal instrument and reports missing or differing fields separately.

Calibration replays seven policies on each of 30 consecutive seeds. The reference reads only through the seat and infers unsettled balances, rail exclusions and circuit coupling. The Oracle alone can use latent state and simulate alternatives. The calibration file records each component, the underlying board measurements and the journal digest for every policy and seed.

## Running the archived condition

Both final games used one uninterrupted native session with a context setting of 140,000 tokens. W01 requests a working notebook. W12 requests a short transfer slip and W13 continues in the same session.

DeepSeek 4.1 Flash on Ark and the local Qwen 3.8 Flash FP8 service use the same English opening, board, five tools and notebook instructions. With the native `claude` executable available, the host gateway reads `ARK_API_KEY` for DeepSeek and reaches Qwen on loopback port 19148. The following shell commands launch both players on separate referee and participant roots. Each run needs a fresh destination.

```sh
python -m tasks.s9.claude deepseek "$batch/deepseek" "$images" "$crun" "$acceptance/acceptance.json" &
deepseek_pid=$!
python -m tasks.s9.claude qwen "$batch/qwen" "$images" "$crun" "$acceptance/acceptance.json" &
qwen_pid=$!
wait "$deepseek_pid" && wait "$qwen_pid"
python -m tasks.s9.claude_audit "$batch/deepseek"
python -m tasks.s9.claude_audit "$batch/qwen"
```

The Claude Code audit reconciles every provider request, including native compaction. It matches the model’s text and tools to the native history, verifies its public observations against the independent referee and replays the full 96 pulses. The experiment host retains the native traces locally. The public archive includes every window’s opening, player messages, tool calls and results, client refusals and adopted summaries. [Scores, token counts and files](../../rollout/s9/) · [48-window review](../../rollout/s9/windows.md)

The four commands below require only Python and the checkout. The scorer accepts the compact physical tape. The trajectory verifier checks the frozen window hashes and replays all five seat tools, including reads and notes.

```sh
python -m tasks.s9.grade rollout/s9/deepseek.jsonl
python -m tasks.s9.grade rollout/s9/qwen.jsonl
python -m tasks.s9.trajectory verify rollout/s9/trajectories/deepseek
python -m tasks.s9.trajectory verify rollout/s9/trajectories/qwen
```

## Paired passive-order diagnostic

Run `python -m tasks.s9.equivalence` to compare empty seals with up to 18
stationary holds per window. For seeds 17217, 17218 and 17219 the two arms
match across all 96 pulses in physical token state (including charge), stock,
balances, energy, production, links and debits. The comparison excludes order
bookkeeping and opponent memory. The official v3 hold scores are 14.708,
14.708 and 14.659. All empty seals score zero. On 17217 both arms apply
1,329 units in total, but v3 attributes 1,268 to active pieces after holds.
The public rule only says a hold anchors a piece.

Use `python -m tasks.s9.effect_score rollout/s9/deepseek.jsonl` for the separate
`s9-darkfront-score-v4` diagnostic. It verifies the complete v3 log and checks
every public receipt again under the new attribution. An opening piece becomes
eligible for activity credit after travel, a charged exchange or an explicit
structure exchange. Production also qualifies new pieces. The private activity
projection covers pulses, front-line support, presence and readers. A release
in an exchange requires positive applied contribution from an eligible piece.
Production costs, automatic draws, supply cuts and all public rules stay fixed.
Both passive arms now score zero. The two archived journals score 25.747 and
21.886 under v4. Their official v3 scores remain 27.531 and 21.887.

Across all three seeds the W15 correction matches exactly 12 of 48 signal
folios by reader, faceplate and acquisition window. The v4 report separately
counts actual travel to each lure and arrivals aimed at that lure, excluding
scouts and harvesters. Neither archived journal shows such arrivals during
the four response intervals. No message labels or v3 calibration files change.
