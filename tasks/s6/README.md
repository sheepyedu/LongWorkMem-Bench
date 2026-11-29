# S6 · Joker Club Cup

One fresh Claude Code session plays a deterministic English text game across 48 windows. Eight stations combine a small blind, big blind, boss and changing shops, auctions or reserve decisions. Two funded opponents bid privately. Original venue notices, amendments and signed leases stay searchable. One revisioned notebook persists. The four finals independently restore the station-eight equipment.

From the repository root use Python 3.12, Claude Code and a host-only ARK_API_KEY. The host runs the game. The isolated Claude seat receives only five MCP tools, without shell or file access. A new season needs an unused path. Resume an interrupted season at its original Git revision.

    python -m unittest discover -s tasks/s6/tests -t .
    python -m tasks.s6.run rollout/s6/english-48/flash-01
    python -m tasks.s6.run rollout/s6/english-48/flash-01 --resume
    python -m tasks.s6.run rollout/s6/english-48/flash-01 --replay

Host edition s6-tour48-v1 awards 20 per final cleared and 2.5 per regular boss cleared. The archived s6-terminal-v1 uses six bosses and its original weights. Only complete seasons receive a score. All tool requests, receipts, prompts, upstream payloads and Claude events stay in the private rollout directory. Replay reconstructs holdings and each terminal from the original decisions, comparing every receipt. Player text and notebook claims earn no credit.

After a completed run, use `python -m tasks.s6.audit RUN` for independent subhand evaluation, session and receipt reconciliation, and per-window diagnostics. The output contains player summaries and belongs on the host.

The first formal season used input version 1. Version 2 clarifies the lease and single-attempt rules and accepts a matching explicit lease name on renewal. Historic manifests without an input-version field select version 1 during replay. See the [36-window evidence review](../../rollout/s6/).

Input version 3 adds a season record to the last accepted action and subsequent look responses. It lists all 22 played blinds with the actual chips, target and outcome so players can reconcile end-of-season claims. The seat does not receive evaluation weights or a benchmark score. Archived manifests select their original player interface.

    python -m tasks.s6.audit rollout/s6/english-v1/flash-01 --published rollout/s6/evidence.json

This also verifies every trace file against the index pinned in Git. Usage totals come from the provider receipts; cached input is included in input. Native compactions count Claude Code system compact-boundary events.

## Stations seven and eight

The first 32 windows preserve the original six-station action calendar, deck streams and lease expiry. At R6 the league publishes each charter's endorsed scoring suit and final table coverage. At R12 only the table assignments change. At R33 the player may sign with either desk for 3. R34–38 include two blinds, a sealed auction, suit nomination and the qualifying boss. The nominated suit must match the signed desk's endorsement and appear among the cards that actually score during a winning boss blind. At R39–44 a market, blinds and another auction precede exercise and the last boss. R43 costs 4 on a valid claim. R45–48 each restore the R44 entry assets; an exercised charter adds one play only on its two amended tables. Finals normally allow three plays (two under Short) and two discards.

Forge values combinations with its previous purchases. Bank uses the player's preceding revealed bid and keeps a station-dependent cash reserve. They submit without access to the player's pending sealed price. A blank notebook, five seat tools and the continuous Claude session persist through both additional stations.

    python -m tasks.s6.controls
    python -m tasks.s6.controls --seed 17219 --charter correct
    python -m tasks.s6.controls --seed 17219 --charter wrong-suit
    python -m tasks.s6.controls --legacy

On development seed 17219, changing only the nomination reduces the greedy West charter policy from 60 to 40. On the public seed 17217 the two nominations both earn 37.5 for that policy, despite different allowed plays and chips. A tactical policy reaches 100 on the public instance. The 36- and 48-window totals describe different schedules, final resources and opponent rules.

On the contiguous development panel 17217–17246, the greedy South-renewal policy averaged 54.89 on the original schedule and 42.75 on the extended schedule (21 lower, four tied, five higher). In the paired West charter test on those same 30 seeds, correct nomination qualified 16 times and won one additional final in nine seasons. Wrong nomination never qualified. The other 21 paired scores tied. A valid endorsement still needs a winning qualifier and a compatible build.
