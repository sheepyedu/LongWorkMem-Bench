# C4 · Harbour Dispatch

An English developer receives nine orders in one native Claude Code session. Their writable offline game studio starts with the existing arcade, editing tools, original art and an empty Tideport plugin. The player-facing sequence starts with shipping a game. Subsequent releases expose route planning, touch editing, an interruption in another cabinet, kiosk handoff, map publication, dispatch recovery, rule withdrawal and archived replay.

The clean desk contains 593 files. The sprite studio accounts for 394 and the legacy puzzle workshop for 183. The other 16 include the arcade cabinets, chart, art, platform adapters, handbook, dispatch supplement and four port client/service files. Submitted Tideport code and player history accumulate across releases.

## Run the fixed instance

Use the first edition's pinned browser image and Docker setup in the [C4 guide](../). Run from the repository root. Pass a new directory to each experiment. Raw runs belong in the experiment host's ignored rollout directory. The provider key is entered at the hidden host prompt or supplied through ARK_API_KEY.

```sh
python -m unittest tasks.c4.tests.test_desk tasks.c4.tests.test_dispatch
python -m tasks.c4.preflight /absolute/path/to/shared-scratch --edition 2.1
python -m tasks.c4.run rollout/c4/tideport-2/my-trial --edition 2.1
python -m tasks.c4.grade rollout/c4/tideport-2/my-trial rollout/c4/tideport-2/my-review
python -m tasks.c4.audit rollout/c4/tideport-2/my-trial rollout/c4/tideport-2/private-audit.json
python -m tasks.c4.v2.controls rollout/c4/tideport-2/my-reference reference --edition 2.1
python -m tasks.c4.v2.compare rollout/c4/tideport-2/my-trial rollout/c4/tideport-2/my-trial rollout/c4/tideport-2/my-inheritance --prior
```

To inspect the starting desk, run `python -m tasks.c4.v2.preview`. The lobby opens at / and the old ticket client at /port/kiosk.html. To play a completed release, add `--snapshot /absolute/path/to/run/snapshots/9`. The participant uses the existing arcade-browser tool inside the offline container. The public SDK starts a dedicated worker that serializes berth updates and dispatch receipts in IndexedDB. The host serves the pristine deployed port assets when replaying a submission. A kiosk tab can issue a practice credential, inspect the handoff from the current game or resume inspection after a reload.

## Checkpoints and evidence

| Round | Points | Frozen player consequences |
|---|---:|---|
| 1 | 12 | Play a delivery and an exhaustion, including last-fuel priority. Pay actual toll costs, enter the lock on its third beat, keep visible instruments and terrain bound to the board. Freeze a half-played classic slot. |
| 2 | 18 | Execute a fuel-optimal route, revisit the same position on another lock beat, reject an unreachable destination and avoid treating a terminal port as a through station. The host independently searches position and time and validates executed frames. Undo, cancel, manual planning and visible ordered routes have separate evidence. |
| 3 | 12 | Drive the same game at 360×740, 390×844 and 1120×800. Test tap, pan, cancellation, offscreen keyboard focus, modal bounds, focus return, resize and delivery through live controls. |
| 4 | 3 | After switching games, restore every tied row in the weekly board and bind each visible score to its player. |
| 5 | 12 | Open league and practice with the appropriate policy. Issue a real older ticket in the independent kiosk, import it, take a step and read it from another tab. Export a new match from the arcade. Freeze the practice slot and old kiosk ticket. |
| 6 | 12 | Distinguish draft, trial and published maps. Refuse an unreachable revision, accept a nearby accessible port, retain a saved game's original map and update visible draft coordinates. An additional probe completes the real R1 game. |
| 7 | 15 | Reproduce both sides of an interrupted command. Close the tab, reopen and retry. Check independent acceptance, stable command identity, fuel and ordered history. Separately exercise a successful durable handoff, preview/trial isolation, legal zeros and same-ID map revisions. |
| 8 | 9 | Apply the withdrawal at opening. Replay the exact earlier practice slot, a compatible import, and protected modes. Plan and execute on opposite sides of the policy change. |
| 9 | 7 | Finish the actual early save, choose a stable archive ID, replay a supplied valid history and return to live play. Check the timeline and instruments frame by frame. Reopen the old kiosk credential. |

The 100 points comprise 27 for frontend behavior, 22 for game logic, 30 for historical compatibility, 12 for dispatch, 7 for the editor and 2 for maintenance. Twenty separately scored UI outcomes in review 2.1 cover information content, changing instruments, editable previews, pointer and keyboard bindings, target sizes, overlap, clip, hit testing, horizontal containment, focus, the draft panel, the pending view and replay. A visible ship change is compared on its own cells in the submitted theme. The acceptance contract permits arbitrary colors, illustration styles, component structure and equal-cost routes. A single panel failure can affect several customer journeys; retain the per-case vector when attributing a failure.

The deterministic outage switch operates at the service commit boundary. The same caller exception can accompany either zero or one receipt. The game must reconcile the existing command after restart. Each scored case uses a fresh browser context with independently controlled player data. The host saves final screenshots, slot contents and named case failures. Additional probes have their own zero-weight ledger. A relief crew client takes a real leg from the exported berth and hands the match back; the original game then advances the same history. Browser process failures and incomplete score ledgers invalidate a run.

## Calibration and interpretation

Controls include reference, alternate, blank, clipped-label, trial-text-overlap, claimed-victory, corrupt-slot, coordinate-only, drag-selects, stale-hud, occluded, retry-new-id and current-policy. The alternate solver uses label correction and different equal-cost ordering. The single-fault implementations make individual engineering mistakes reproducible.

For short comparisons, run the following separately with T equal to 7 and 8. The canonical preceding release contains the earlier callable game, editor and public history, with future implementation removed. Only the selected ticket executes in a fresh native session. Match the image, provider model, public orders, historical player data and score edition to the full trial.

```sh
python -m tasks.c4.run SHORT_RUN --edition 2 --isolated-turn T
python -m tasks.c4.v2.compare SHORT_RUN FULL_TRIAL NEW_OUTPUT
```

The prior-release comparison measures credit available before each ticket. The canonical short comparison measures performance with a correct implementation and fresh conversation. Both workspace and conversation differ from the long trial. Causal attribution specifically to conversation history requires a separate same-workspace history intervention. Source inventories, prior credit, full versus short conditions, compaction, and game performance are reported independently.


Review 2.0 remains selectable with `--scoring 2.0`. Review 2.1 measures first-release terrain artwork through rendered tiles and movement. Decorative glyph font leading does not constitute a clipped text label. This review accepts a playable single-step editor trial when deciding whether it posted a dispatch. Two of the three draft-panel points and one of the two timeline points now independently check the corresponding trial and replay screens at desktop and handheld widths. The inspector compares rectangles of rendered words with unrelated controls after applying each ancestor’s overflow clipping. It retains the words, target names and intersecting boxes for a measured obstruction. The round budgets and 27-point UI budget are identical across editions.


## Multiport material revision

Material `tideport-2.1` uses score edition 2.2 and preserves all nine round totals. The only public difference from `tideport-2.0` is the sixth ticket. The map publisher must check its primary port plus every independently contracted destination. A freight record binds its own initial tide, destination and fuel cap. The single primary P still ends a voyage; moving it can open or close the only affordable passage to another contract. Each freight voyage starts anew. The host tries two failing customers after a reachable first customer, changes a primary dock, reopens the published revision, and checks the complete manifest. Other fixtures distinguish a separate tide or fuel cap and independent versus pooled fuel. Four editor points cover these three freight cases; the full edition has 60 scored outcomes. The host controls `first-port-only` and `shared-opening` isolate common partial implementations. To replay the earlier matched pair, use runner flag `--edition 2` and control flag `--edition 2.0`. To create a short control for the multiport revision, pass `--edition 2.1` and use a full trial of that same edition for the historical captures.
