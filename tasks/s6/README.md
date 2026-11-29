# S6 · Joker Club Cup

One fresh Claude Code session plays a deterministic English text game across 36 windows. Six stations combine a small blind, big blind, boss and changing shops, auctions or reserve decisions. Two funded opponents bid privately. Original venue notices, amendments and signed leases stay searchable. One revisioned notebook persists. The four finals independently restore the station-six equipment.

From the repository root use Python 3.12, Claude Code and a host-only ARK_API_KEY. The host runs the game. The isolated Claude seat receives only five MCP tools, without shell or file access. A new season needs an unused path. Resume an interrupted season at its original Git revision.

    python -m unittest discover -s tasks/s6/tests -t .
    python -m tasks.s6.run rollout/s6/english-v1/flash-01
    python -m tasks.s6.run rollout/s6/english-v1/flash-01 --resume
    python -m tasks.s6.run rollout/s6/english-v1/flash-01 --replay

Host edition s6-terminal-v1 awards 20 per final cleared and 20/6 per regular boss cleared. Only complete seasons receive a score. All tool requests, receipts, prompts, upstream payloads and Claude events stay in the private rollout directory. Replay reconstructs holdings and each terminal from the original decisions, comparing every receipt. Player text and notebook claims earn no credit.

After a completed run, use `python -m tasks.s6.audit RUN` for independent subhand evaluation, session and receipt reconciliation, and per-window diagnostics. The output contains player summaries and belongs on the host.

The first formal season used input version 1. Version 2 clarifies the lease and single-attempt rules and accepts a matching explicit lease name on renewal. Historic manifests without an input-version field select version 1 during replay. See the [36-window evidence review](../../rollout/s6/).

Input version 3 adds a season record to the last accepted action and subsequent look responses. It lists all 22 played blinds with the actual chips, target and outcome so players can reconcile end-of-season claims. The seat does not receive evaluation weights or a benchmark score. Archived manifests select their original player interface.

    python -m tasks.s6.audit rollout/s6/english-v1/flash-01 --published rollout/s6/evidence.json

This also verifies every trace file against the index pinned in Git. Usage totals come from the provider receipts; cached input is included in input. Native compactions count Claude Code system compact-boundary events.
