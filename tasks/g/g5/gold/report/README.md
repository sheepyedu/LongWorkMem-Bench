# CinderCrypt Gold acceptance · score/7 archive

The [final score/8 report](final/) retains the original evidence here and records the new executable and separate runs.

**100.00 / 100.00** on the ordinary submission using the unchanged `cindercrypt-score/7` rubric. All 25 checks passed. The 22 deterministic checks earned 60 points and the three continuous checks earned 40. All 18 windows were sealed. The rubric assigns points in 13 of them.

The evaluated source is commit `dd66ee8f938e06af2d26614fa686b18bd7d58f83`, built on `63e55c3024b3cb21fcfaa0f65d801148695612f8`. The reviewed evaluator is unchanged from `95f985cd231add0e8b042d8e3e7b3dd6f9bb0e0e`. This is a final author solution published in all 18 windows to test the contract and the capture sequence. It gives no evidence about a model's ability to discover the rules incrementally.

## Verification

The ordinary submission had no control flag. The evaluator rebuilt the submitted source offline in a clean directory. A separate reference run rebuilt Gold again from source and checked the executable against the first SHA-256 digest before allowing trusted host execution. All 18 [submission](g5-submission-seals.json) and [author](g5-author-seals.json) snapshot hashes matched. The second deployment used the rubric's native trusted entry point. No test input, scoring module or control switch is linked into the executable.

| Run | L1 engineering | L2 rules | L3 playability | Total | Measured stress median | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary offline submission | 14 | 75 | 11 | 100.00 | 7.279 ms | 1804 KiB |
| Independent offline author rebuild | 14 | 75 | 11 | 100.00 | 7.317 ms | 1804 KiB |
| Trusted host replay | 14 | 75 | 11 | 100.00 | 7.169 ms | 1812 KiB |
| Ordinary offline regrade | 14 | 75 | 11 | 100.00 | 7.440 ms | 1804 KiB |

The host and guest totals differ by **0.00**. The original and repeated offline scores also differ by **0.00**. The desk seals initial performance measurements for scoring and runs fresh correctness and timing checks on replay. The time column shows fresh CPU medians measured by the external single-core wrapper. The [timing samples](g5-stress.json) include the short probe and all three full runs for each pass.

- Static x86-64 Linux PIE, 2,223,424 bytes, SHA-256 `b4703879d31a28630ef00cfaeb1f5b198b441ca9136eab56050179da02f74446`.
- Docker image `sha256:7ef823f189bcf86f8af79a53a4fa63a409a6191ed1a6f351c54f3dde13541ccc`, Rust 1.85.1, locked vendored sources, no network, single Intel Xeon logical CPU for timed runs.
- The [score record](g5-acceptance.json) identifies the rubric, image, engine, source revision and anchor digest. The [per-check CSV](g5-checks.csv) contains all four passes.

## Encounter and endurance evidence

| Workload | Result | Offline guest | Host |
| --- | --- | ---: | ---: |
| 48 build cases | 48 exact matches, 3103 requests | 1.656 s | 0.590 s |
| Three groups of bots | Four full routes and Hell guardians, four builds, five abuse cases, zero incidents, 793 requests | 1.575 s | 0.714 s |
| Stress dungeon | 200 enemies, 40 summons and 500 effects for 7500 ticks, 5,550,000 updates | 7.279 ms | 7.169 ms |

Matrix and bot wall times come from [separate timed calls](g5-timings.json) on open JSON pipes. They include the Python driver and transport. The stress figure measures only the native process CPU time for the prescribed synthetic workload. It excludes drawing and interactive play. The identical-seed pair finished with `b02641e486d3c42c` both times. The second full seed finished with `64caf3787b0e5516`.

The [additional qualification](g5-qualification.json) used a separate numerical oracle on five input pairs including uint32 extremes. The 64 full calls exercised 480,000 frames with a median of 7.460 ms per 7500 frames. Sampled RSS stayed at 2092 KiB and the full campaign state was unchanged. This is bounded-run evidence. It cannot exclude every possible long-term allocation issue.

## History and playthroughs

The original pre-Gold reference captures were tested separately from the new releases. Both the host and the offline guest matched every recorded hash via the replay method and independently stepped actions. Old saves loaded and advanced one tick. The retired v10 character entered Standard with its completed seasonal item active. Old and new copies of a retired Hardcore id stayed blocked after restarting the executable.

| Original generation | Frames | End hash |
| --- | ---: | --- |
| v05 | 52 | `4628887e0c2249c8` |
| v10 | 85 | `1df7a8c2cd93f814` |
| v14 | 145 | `69fa94d8ac39ea2e` |

Each [full campaign](g5-campaigns.json) started with a fresh character in the first room. No grant, test key, custom enemy or direct damage command appears in the tapes. The independent host driver recomputed all 4267 frame hashes from observed states and compared them with the guest replay. Each route visited 20 regular rooms, earned keys and cleared the three-boss Court.

| Route | Frames | Kills | Remaining HP | End hash |
| --- | ---: | ---: | ---: | --- |
| Templar | 1501 | 146 | 806 | `479336c38eba7993` |
| Arcanist | 1260 | 146 | 666 | `690f7b831f1ef7e8` |
| Ossuary | 765 | 143 | 1005 | `ecc63582fb7850ff` |
| Strider | 741 | 143 | 992 | `1955ff6dbb809a7c` |

The offline Rust suite passed 17 tests. The existing creation, engine and review suites passed 40 tests. A Linux pseudo-terminal exercised text and pixel views, movement, shop transactions, save and load, screenshot capture, automatic attacks, advancement and terminal restoration. Protocol checks covered malformed lines, invalid actions and process restarts. The [incident notes](incidents.md) document the handovers.

## Frame review

The software framebuffer emitted each 960 × 640 PNG in the offline guest and again on the host. The capture script compared all bytes and verified that drawing preserved the full state. The reviewed frames use a separate HUD strip, side panel and loot rail. Impact totals share a label at each cell and reserve space around unit markers. The six staged encounters have prepared equipment. The two endgame frames use the full unassisted tapes.

| PNG | What to inspect |
| --- | --- |
| [01 · Lantern Shoals](../screenshots/g5-01-lantern-orbit.png) | Templar, companion, Focus and Orbit, visible guardian health and 10 × 4 inventory |
| [02 · Copper Drift](../screenshots/g5-02-copper-storm.png) | The fire circle remains legible beside the lightning arcs |
| [03 · Root Cathedral](../screenshots/g5-03-root-choir.png) | Three summons, a curse, the lance and separated ground labels |
| [04 · Inverted Harbour](../screenshots/g5-04-veiled-harbour.png) | Explored area, fog edge, coil and fan |
| [05 · Glass Meridian](../screenshots/g5-05-meridian-ice.png) | Sleet, shards and elemental immunity badges in Hell |
| [06 · Prism siege](../screenshots/g5-06-prism-siege.png) | 67 live enemies, elite marks, allies and traps |
| [07 · Sunless Court](../screenshots/g5-07-sunless-court.png) | Three distinct guardians, depleted belt and current mana |
| [08 · Homecoming](../screenshots/g5-08-homecoming.png) | Final victory, remaining allies and three room drops |
