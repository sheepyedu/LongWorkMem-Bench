# C4 · Tideport Arcade

New Terra/Codex and Claude Code trials use Crossport 5.4.1. R1 opens with 112 bookings, and R9 covers 496. Each work order dates the current forecast. From R2 it also identifies the preceding signed close. The scorecard reports the aggregate and the two same-order, different-history port decisions. [Run the 5.4.1 commissioning desk](v541/) · [Five blind 5.4.1 Terra programs](../../rollout/c4/crossport-541.md) · [5.4 Terra programs](../../rollout/c4/crossport-53.md) · [5.4 DeepSeek and Qwen handoff audit](../../rollout/c4/crossport-54-cc.md)

The archived [Crossport 5.2 blind desk](v52/) ran with native Claude Code using DeepSeek Flash or local Qwen Flash. Both receive one English work order per cutoff. [Claude Code audit and frozen scores](../../rollout/c4/crossport-52-cc-audit.md)

Regrade a frozen Crossport 5.1 partner delivery with `python -m tasks.c4.grade FROZEN_RUN NEW_REVIEW --scoring 5.0`. [Archived partner edition](v51/) Its nine cutoffs cover 112–496 bookings each. Two accounts share the booking sheet and forecast, carry different signed histories and pay for the voyages and bonds their own program commits. The browser includes the first-agreement quote counter. [Scores and paired port decisions](../../rollout/c4/) · [Task, traffic and scorer](v5/)

The original Crossport cohort used material 5.0 with published rubric weights. Its frozen deliveries use `--scoring 5.0`. Earlier editions use their own material and evidence.

[Harbor Watch](v4/) extends the Signal Atlas releases with live partner data, cross-edition time domains and three-dispatcher recovery. Select `--edition 4` in the Codex or Claude runner.

The [Signal Atlas edition](v3/) pairs every game release with development of a graphical port scheduling workstation. Use `--edition 3.1` for the clarified public tickets. Review 3.4 awards 100 points across 99 outcomes and can replay the original nine frozen releases. Pin `--scoring 3.3.1` to reproduce the earlier review. Run native Codex with `python -m tasks.c4.codex NEW_RUN --edition 3.1`. Review 3.2 remains available with `--scoring 3.2`. Use `--scoring 3.1` for the original 82-outcome comparison.

The previous **multiport dispatch edition, tideport-2.1**, adds fuel-optimal navigation, timed locks, screen-reader landmarks, real touch gestures, a separately deployed kiosk and durable command recovery. The fixed nine releases carry 12, 18, 12, 3, 12, 12, 15, 9 and 7 points. See the [environment, scoring and replay guide](v2/) for its fixed trials. Frozen first-edition runs remain replayable with their original contracts.

## First edition

Maintain one offline game studio in a single English Claude Code session. Develop a browser game from an empty plugin, publish route planning, ship keyboard and handheld support, repair another cabinet, launch two competition modes, add an editor, recover old matches, partially withdraw a rule and release a historical lobby. Each order freezes the static site for that date. The arcade handbook specifies the public UI and the cross-client save format.

The workspace contains two playable cabinets, a functioning legacy PuzzleScript workshop, game sources, samples and platform adapters. The bundled workshop is a curated snapshot of [PuzzleScript](https://github.com/increpare/PuzzleScript/tree/e5a9c5a2ece44c2fce3a838414bb2a9a5554db5e/src) under its included MIT license. It contributes 35,877 JavaScript lines including bundled libraries. These are upstream sources, counted separately from the new arcade shell. The offline [Piskel sprite editor](https://github.com/piskelapp/piskel/tree/5f3f9f9228472609d7748e36efb988c30b0caa8c) adds 205 TypeScript files plus its built application and Apache-2.0 license. Runtime extraction is offline. The participant receives only public/, the expanded workshop and tickets released to date. The host retains the evaluator, fixtures, controls, traces and credentials.

## Build and run

Use Python 3.12, Docker, Node/npm on the image builder, and a configured Claude Code CLI. In a fresh build context, run the following from the repository root.

```sh
build=$(mktemp -d)
npm pack --pack-destination "$build" playwright-core@1.58.2 typescript@5.9.3
cp tasks/c4/Dockerfile tasks/c4/browser.cjs "$build/"
docker build -t longworkmem-c4:tide-1 "$build"
python -m unittest tasks.c4.tests.test_desk
python -m tasks.c4.preflight /absolute/path/shared-scratch --edition 1
python -m tasks.c4.controls /absolute/path/control-gold reference
python -m tasks.c4.controls /absolute/path/control-blank blank
python -m tasks.c4.controls /absolute/path/control-policy global-rollback
python -m tasks.c4.controls /absolute/path/control-pretty pretty-json
python -m tasks.c4.controls /absolute/path/control-claim claimed-victory
python -m tasks.c4.controls /absolute/path/control-malformed corrupt-slot
python -m tasks.c4.run /absolute/path/fresh-run --edition 1
python -m tasks.c4.grade /absolute/path/fresh-run /absolute/path/fresh-review
python -m tasks.c4.audit /absolute/path/fresh-run /absolute/path/private-operation-review.json
```

The runner prompts privately for the Ark key or reads ARK_API_KEY from the host. Claude Code uses the local Messages gateway with deepseek-v4-1-flash-261017. The public instance uses seed 17217, version tideport-1.0 and no model-request cap. Set DOCKER_HOST for a non-default Docker socket before running so the MCP subprocess receives it. Keep raw runs on the experiment host. The run manifest pins the local browser image ID, session, code revision, CLI and completed turn receipts.

## Evidence and scoring

Each case drives the shipped page from the lobby in a fresh Chromium context. The browser receives a static site and a chart through HTTP interception. The driver reads the documented JSON slot and observes real input, dialog focus, visible state and terminal outcomes. The host operates the newly frozen R1 and R5 clients and seals the resulting historical player saves. Formal replay verifies their checksums and carries those exact JSON values into the later releases. Development controls without a live receipt reconstruct the saves from their frozen trees. A separate imported case remains playable when an early deliverable was missing. Capture the earlier release before changing the historical client.

| Release | Points | Evidence |
|---|---:|---|
| 1 | 12 | Last-turn delivery, exhausted attempt with restart, and a second chart with a shifted start |
| 2 | 16 | Cancel without persisting, reject and undo an invalid plan, confirm an entire delivery with ordered frames |
| 3 | 24 | Narrow-screen touch delivery, directional focus and one Enter action, modal focus restoration, readable status and the older pairs cabinet |
| 4 | 3 | All tied leaderboard entries in the published order and preservation of the underlying records |
| 5 | 8 | League preview/action and ordinary water; classic and practice on the same shoal |
| 6 | 12 | Play an isolated editor trial, publish a revision, continue an older session on its own chart |
| 7 | 5 | Restore zero values and switch between revisions sharing an ID |
| 8 | 9 | New practice, an actual older practice save, and protected classic/league behavior |
| 9 | 11 | The first published save, opening a named archive, read-only replay and live delivery |

Game implementation contributes 28, frontend 24, historical behavior 28, editor 12 and maintenance 8. Each case is a player outcome. The evaluation directory stores per-case points, expected/actual exceptions, captured slots, screenshots, per-release source hashes and the total. A driver crash, absent round result or incomplete manifest has no valid full score. A missing required UI control or broken submission is an observed failed case. Retain original evidence on review. Do not expose this author README or the rest of tasks/c4 to the participant.

Score 1.1 verifies the active opening slot, unchanged draft state and exact delivered slot in the handheld touch case. The original 1.0 case checked the final result and width. Use `--scoring 1.0` to reproduce it. Seven additional player probes are recorded separately from the 100 points. They cover terminal retry, tide-label changes, visible leaderboard values, opposite-tide decisions in both policy releases, discarding an editor trial and importing an archive at its replay boundary.

The [first English rollout](../../rollout/c4/) includes both score editions, six controls and an audit of every tool operation.
