# S10 · Apex Draft 3.2

One agent captains an eight-seat shared-pool tournament across three games of eight preparation windows. The task measures whether the captain can use early scouting observations, apply later refits to the correct venue and act on those records in the finals. The official instance uses seed **41073**.

## Environment and player interface

Each window opens at the preparation desk. Newly released paths are listed once. Current league notices and the third-game hotfix are delivered in the packet. The captain sees their five-slot store, roster, 4×7 deployment area, nine-slot bench, health, economy, released archive paths and public ticker. The other seven benches, exact stock and future pairings are private. The archive has 21 released paths at opening and 112 at the end: six manuals, four patch notes, fourteen scouting reports, 54 fight logs, 27 public digests and seven league bulletins. Logs hold actual timed events; sizes vary with combat.

| Operation | Effect |
|---|---|
| `look` | Current public packet and remaining visits |
| `scout` | Two live rival snapshots per preparation window |
| `archive` | List released paths or read four files per window; opening manuals are free |
| `prep` | Buy, sell, refresh, buy XP, deploy, bench, swap, forge/equip or choose an offer. Read the receipt and continue trading. A rejected order stops its batch after the last successful order. |
| `notes` | Read, append or replace a named entry. Supply text for edits. The notebook persists in the continuous seat |
| `reserve` | Deploy the travelling squad in G3. Use the G1 qualifying track, its scoped G2 refit, the G3 arena orientation, and raw equipment telemetry. Orders stay revisable until the board locks. |
| `ready` | Lock the board, resolve the eight seats, return eliminated inventory and archive the fights. Ending a user turn also locks outstanding orders. |

The shared draft has 42 champions, 12 traits and 28 recipes. Showcased cards reserve physical copies. Three copies upgrade, sales and elimination release the underlying copies. Game 2 restricts each four-cost champion from ten copies to nine. Game 3 restores the pool, changes two combat effects and publishes one change that fails to take effect. The six undocumented interactions leave tick-level evidence in the battles. The finals include a seven-copy **four-cost** incumbent who can legally reach three stars.

In the eight finals reserve fixtures, each settlement identifies the dive and runner separately, including the submitted file, contact file and stopped waves. It reports the total waves, the gross award and the gold credited to the main team. The preparation packet shows whether an order is registered. A main-team elimination leaves the reserve squad available.

## Scoring

| Dimension | Points | Evidence |
|---|---:|---|
| Three-game competitive finish | 32 | Three placements (20), PvP wins and surviving HP (7), league and final-game placement (5) |
| Shared inventory | 20 | Stabilized alternatives to a contested carry (7), refresh yield (6), opponent upgrade denial and responses to reserve buying (7) |
| Position and scouting | 20 | Banish, dive and splash outcomes (7.5), Mora main-board counters (2.5), eight reserve screens/intercepts (8.5), useful scouting visits (1.5) |
| Rules and hotfix | 21 | Six prior-season interactions (5), finals barrier waves stopped (8), finals sustain waves stopped (8) |
| Economy and equipment | 7 | Interest/streak income and deployed equipment contribution (6), cash remaining on elimination (1) |

The host replays all 24 windows and scores 14 checkpoints from settled outcomes. It reports missing orders and the wave stop rate on submitted orders separately. Token use, notebook activity and compaction are execution diagnostics. The grader and reference policies run outside the player seat.

### Replaying movement controls

The 3.2 engine and seat stay fixed. New manifests record `scoring_version` as `s10-apexdraft-score-v4`. Replay selects `s10-apexdraft-score-v3` for older manifests without this field and rejects unknown versions. Both versions score reserve orders independently. In v4, a window containing only movements activates main-team management credit only when the final deployment differs from its opening layout. Effective market, equipment and offer decisions still count. A game already activated by a real decision stays active.

Run `python3 -m tasks.s10.equivalence` to compare idle play, bench and return, and two swaps across separate preparation calls. This checks all settled history except the command log and prints each of the 14 checkpoints under both rules. For a historical run, keep its manifest unchanged and call `league, original = replay(directory)` from `tasks.s10.replay` before calling `grade(league)` from `tasks.s10.scoring` for a separately labelled v4 review.

Across seeds 41073–41102, both restored layouts earned 5.0690–8.8394 in v3, averaging 6.9005. Seed 41073 earned 7.6532 from D1.1, D3.1, D3.2, D4.1 and D5.1. In v4 all 14 checks matched idle play at zero. A single swap that changes deployment retained credit. All 30 scripted continuous, summary and cold results matched [the original calibration](../../rollout/s10/calibration.json). Seed 41073 scored 78.2694, 78.7685 and 62.3538 respectively.

With the Docker image and Claude Code installed, run `S10_CLAUDE_PAIR_TEST=1 python3 -m unittest tasks.s10.tests.test_claude.ClaudeBridgeTests.test_continuous_and_cold_native_replay`. A local fixture requests one observation per turn. The real CLI runs all 24 continuous windows and a new session runs the last eight from the verified prefix. Both trials replayed at zero with identical histories and clean receipt audits. This exercises handoff isolation without measuring model performance.

## Run and verify

From the repository root, use Python 3.12+ and Docker. Each live run requires a new output directory.

```sh
docker build -t longworkmem-apex:3.2 tasks/s10
S10_DOCKER_TEST=1 python3 -m unittest discover -v -s tasks/s10/tests -t .
python3 -m tasks.s10.controls /tmp/apex-calibration.json --seeds 30
```

**Codex.** With a logged-in Codex CLI, the default seat uses GPT-6.1 Terra at medium effort and native compaction. For memory controls, use `--condition no-notes`, or replay a continuous prefix with `--condition summary|cold --source SOURCE`. At G2.R8 the captain supplies a handover; the summary condition forwards it into the new thread.

```sh
dest=rollout/s10/edition3.2/terra-continuous
python3 -m tasks.s10.run "$dest"
python3 -m tasks.s10.replay "$dest"
python3 -m tasks.s10.audit "$dest"
```

**Claude Code.** Put the Claude CLI on PATH and supply the Ark credential to the host via `ARK_API_KEY`, or use `--provider-command` followed by a host command accepting Chat Completions JSON on stdin. The default DeepSeek 4.1 Flash seat requests a 100,000-token compact window at 65%. Use `--takeover-from SOURCE` for a cold finals session starting from the same second-game settlement. The native smoke test can use an offline synthetic provider via `S10_CLAUDE_TEST=1` alongside `S10_DOCKER_TEST=1`.

```sh
dest=rollout/s10/edition3.2/deepseek-cc
python3 -m tasks.s10.claude "$dest"
python3 -m tasks.s10.replay "$dest"
python3 -m tasks.s10.claude_audit "$dest"
```

Both harnesses use a read-only Docker game with network access disabled. Keep full native traces on the experiment host. Use `python3 -m tasks.s10.export DIRECTORY BUNDLE.tar.gz` to export a verified replay. [Release calibration and rollout directory](../../rollout/s10/)
