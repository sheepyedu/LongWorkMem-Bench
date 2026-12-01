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
| `notes` | Private named notebook, continuously available in the official run |
| `ready` | Lock the board, resolve the eight seats, return eliminated inventory and archive the fights. Ending a user turn also locks outstanding orders. |

The shared draft has 42 champions, 12 traits and 28 recipes. Showcased cards reserve physical copies. Three copies upgrade, sales and elimination release the underlying copies. Game 2 restricts each four-cost champion from ten copies to nine. Game 3 restores the pool, changes two combat effects and publishes one change that fails to take effect. The six undocumented interactions leave tick-level evidence in the battles. The finals include a seven-copy **four-cost** incumbent who can legally reach three stars.

## Run and verify

From the repository root with Python 3.12+, Docker and a logged-in native Codex CLI:

```sh
docker build -t longworkmem-apex:2 tasks/s10
S10_DOCKER_TEST=1 python3 -m unittest discover -v -s tasks/s10/tests -t .
python3 -m tasks.s10.controls /tmp/apex-calibration.json --seeds 30
batch=rollout/s10/invitational-v2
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
| Three-game competitive finish | 40 | Three placements (28), PvP wins and surviving HP (7), league and final-game placement (5) |
| Shared inventory | 20 | Stabilized alternatives to a contested carry (7), refresh yield (6), opponent upgrade denial and responses to reserve buying (7) |
| Position and scouting | 16 | Banish, dive and splash outcomes (7.5), adapt to Mora's observed preferences (5.5), useful scouting visits (3) |
| Rules and hotfix | 16 | Six observable prior-season interactions (8), two implemented changes (4), retained effects including the advertised healing change (4) |
| Economy and equipment | 8 | Interest/streak income and deployed equipment contribution (6), cash remaining on elimination (2) |

All 14 items are continuous or additive and reconstructed from host events. Missing tactical opportunities earn no tactical points in this edition. The evidence list shows which opportunities occurred. The blockade check compares the rival's upgrade probability with and without benched copies, enumerating a tier-conditioned finite draw exactly. It reports an estimated opportunity effect. No claim about the player's private intention is required. Tokens, compact events and notes carry no points.

Development calibration uses 30 adjacent seeds and six scripted baselines. The public coach and myopic policy use seat operations. The private comparator can select among complete policy trajectories using future outcomes; it gives a reachable score, not a mathematical upper bound. The notebook serialization control checks equality when the same information is preserved. The Game 3 handoff keeps the exact simulator state and varies the coach's carried history. Those controls use scripts. The native experiment also compares two full continuous runs with and without the notebook. At G2.R8 both captains receive the same request for a short handover. To test the value of history, reproduce windows 1–16 of the continuous-notebook run in a fresh engine and start a fresh native thread for G3. One incoming captain sees the previous captain's handover, the other sees only the current desk. Both have empty notebooks and identical access to the public archives. Their 100-point scores include the same frozen first two games. Their usage counts cover only their own eight native turns. A separate paired test keeps the final public packet identical and flips the earlier corner history: the two placements exchange which one is hit by Mora's banish.
