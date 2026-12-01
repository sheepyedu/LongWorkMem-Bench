# S10 · Apex Draft

An English text-only auto-battler tournament for one native agent seat. Three games of eight preparation windows share a league table, seven opponents and the coach's conversation. The next game resets rosters, shops, health and match exclusions. Rival scouting habits and league points persist. The official instance uses seed **41073**.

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

## Run and verify

From the repository root with Python 3.12+, Docker and a logged-in native Codex CLI:

```sh
docker build -t longworkmem-apex:3.2 tasks/s10
S10_DOCKER_TEST=1 python3 -m unittest discover -v -s tasks/s10/tests -t .
python3 -m tasks.s10.controls /tmp/apex-calibration.json --seeds 30
batch=rollout/s10/edition3.2
python3 -m tasks.s10.run "$batch/continuous"
python3 -m tasks.s10.run "$batch/no-notes" --condition no-notes
python3 -m tasks.s10.run "$batch/summary" --condition summary --source "$batch/continuous"
python3 -m tasks.s10.run "$batch/cold" --condition cold --source "$batch/continuous"
python3 -m tasks.s10.replay "$batch/continuous"
python3 -m tasks.s10.audit "$batch/continuous"
```

The launcher uses GPT-6.1 Terra, medium effort, one continuous Codex thread and default native compaction. The engine runs read-only with no network or filesystem mounts. A clean client home exposes the dynamic seat tools. The host alone holds the grader, controls and journal. A unique output directory protects earlier attempts. Each window saves the exact prompt, native messages including tool responses, assistant reply, usage update, settlement and sequence boundary. Replay rejects divergent packets, receipts, windows and terminal states. A failed transport or interrupted tournament has no official score.

## Host scoring and memory controls

| Dimension | Points | Evidence |
|---|---:|---|
| Three-game competitive finish | 32 | Three placements (20), PvP wins and surviving HP (7), league and final-game placement (5) |
| Shared inventory | 20 | Stabilized alternatives to a contested carry (7), refresh yield (6), opponent upgrade denial and responses to reserve buying (7) |
| Position and scouting | 20 | Banish, dive and splash outcomes (7.5), Mora main-board counters (2.5), eight reserve screens/intercepts (8.5), useful scouting visits (1.5) |
| Rules and hotfix | 21 | Six prior-season interactions (5), finals barrier waves stopped (8), finals sustain waves stopped (8) |
| Economy and equipment | 7 | Interest/streak income and deployed equipment contribution (6), cash remaining on elimination (1) |

All 14 items are continuous or additive and reconstructed from host events. Missing tactical opportunities earn no tactical points in this edition. The evidence list shows which opportunities occurred. The blockade check compares the rival's upgrade probability with and without benched copies, enumerating a tier-conditioned finite draw exactly. It reports an estimated opportunity effect. No claim about the player's private intention is required. Tokens, compact events and notes carry no points.

Development calibration uses 30 adjacent seeds and six scripted baselines. The public coach and myopic policy use seat operations. The private comparator can select among complete policy trajectories using future outcomes; it gives a reachable score, not a mathematical upper bound. The notebook serialization control checks equality when the same information is preserved. The Game 3 handoff keeps the exact simulator state and varies the coach's carried history. Those controls use scripts. The native experiment also compares two full continuous runs with and without the notebook. At G2.R8 both captains receive the same request for a short handover. To test the value of history, reproduce windows 1–16 of the continuous-notebook run in a fresh engine and start a fresh native thread for G3. One incoming captain sees the previous captain's handover, the other sees only the current desk. Both have empty notebooks and identical access to the public archives. Their 100-point scores include the same frozen first two games. Their usage counts cover only their own eight native turns. A separate paired test keeps the final public packet identical and flips the earlier corner history: the two placements exchange which one is hit by Mora's banish.


## DeepSeek seat and edition history

Edition 3 preserves the three regular games and adds eight finals reserve fixtures. G1 provides venue-specific, ephemeral instrument readings. G2 issues scoped replacements. G3 sends the arena orientation and contact time. The captain deploys a screen, an interceptor, a barrier and a sustain rig before lock, with actual waves protected and gold transferred at settlement. A main-roster elimination leaves the contracted reserve squad available. The 24.5 reserve points depend on these measured outcomes. The unchanged G3 observation in a paired intervention needs a different action when the historical track changes. No archive-read, note-writing or tool-use count earns points.

With Claude Code on PATH, a Docker image built above, and the Ark credential available to the host:

```sh
python3 -m tasks.s10.claude rollout/s10/edition3.2/deepseek-cc
python3 -m tasks.s10.replay rollout/s10/edition3.2/deepseek-cc
python3 -m tasks.s10.claude_audit rollout/s10/edition3.2/deepseek-cc
```

The CC configuration requests a 100,000-token native compaction window at 65% for this diagnostic run. Compaction is recorded from actual native boundaries and checked against subsequent provider inputs. The CLI owns the session. The upstream receives seven seat tools through the existing Ark Chat Completions adapter in direct-response mode. A host credential command is supported via `--provider-command` followed by argv; it reads one provider JSON request on stdin and writes the unmodified response on stdout. The released edition-2 Terra bundles reproduce at commit `77c333a`. Cross-edition grades measure different workloads.


Edition 3.2 names the two contact lanes in the settlement. Each lane exposes the submitted file, actual contact file and stopped waves. The receipt reports the total, gross award and gold actually credited. The final preparation packet and successful prep calls show whether there is a registered reserve order. Closing without one still yields zero reserve waves. The notebook supports appending an observation to a named note; omitting text from an edit returns an error. The host audit reports orders submitted, waves stopped across all venues and the stop rate on submitted orders. A seat submitting nothing has no conditional rate.

The full DeepSeek and cold runs used edition 3.1. Both original bundles replay under their recorded edition. Applying their actions to 3.2 reproduces all 14 scores and all eight venue outcomes for each seat. The continuous seat stopped 26/80 available waves (26/50 on its five submitted orders); cold stopped 31/80 and submitted all eight orders. These are frozen-action comparisons. New model behavior with the revised interface has not been measured. [Original runs and audit](../../rollout/s10/edition3-results.md)

Use `--takeover-from SOURCE` on the Claude launcher to replay the matching continuous run through G2.R8, clear the notebook and start a fresh Claude session. The public opening packet must match at G3.R1. The native smoke test requires a local Claude CLI and uses an offline synthetic provider:

```sh
S10_DOCKER_TEST=1 S10_CLAUDE_TEST=1 python3 -m unittest discover -v -s tasks/s10/tests -t .
```
