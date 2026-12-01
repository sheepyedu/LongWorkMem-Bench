# C4 · Signal Atlas

The fixed English instance `tideport-3.0` runs nine consecutive releases in one Claude Code session. Each release ships part of the multiport cargo game and part of a harbour scheduling workstation. The desk includes the existing two cabinets, tools, deployed port, design brief and revisioned feed. The participant starts with an empty game plugin and builds the Atlas from the lobby. The atlas renderer, scheduler, reference solution and inspection scripts stay on the host; only the brief and sample feed are added to the player desk.

| Release | Cargo game | Signal Atlas commissions |
|---|---|---|
| 1 | Playable fuel, tide, lock and delivery loop | Fold out-of-order records and cancellations; draw a graduated multi-track timetable, signal bars and linked inspector |
| 2 | Manual and least-fuel route planning | Optimize cargo under interval conflicts; bind the manifest, chart bars and two-series load profile to the chosen voyages |
| 3 | Touch editing and keyboard bridge | Anchor zoom around a selection, navigate offscreen departures, inspect the overview by pointer or keyboard on a phone |
| 4 | Repair weekly ties | Rank carrier totals; drill into a fleet and recompute its plan on the filtered timetable |
| 5 | Kiosk handoff, stable identity and archive | Publish an immutable whole-board edition even from a filtered view; reopen a partner publication |
| 6 | Multiport editor, trial and freight validation | Reschedule voyages on a private draft, branch undo/redo, recompute capacity and publish |
| 7 | Recover an interrupted dispatch | Resolve concurrent publications, merge independent moves, expose collisions and preserve unrelated local changes |
| 8 | Bind old and new practice to their opening rules | Adopt turnaround time for new boards and preserve the historical rule in published editions |
| 9 | Archived game replay | Step through earlier boards, draw historical load, classify changes and restore an unpublished live draft and undo stack |

The starting project has 595 regular files. Its 366 TypeScript, JavaScript, CSS and HTML files contain 88,719 physical lines, including the two bundled legacy tools and their dependencies. The count excludes the separate host grading environment.

## Run

Use the existing C4 Docker image and an experiment directory shared with Docker. Raw runs belong under the ignored experiment tree. The grade input must be a complete nine-release manifest. The process reads the provider credential only on the host.

```sh
python -m unittest discover -s tasks/c4/tests
python -m tasks.c4.preflight rollout/c4/signal-atlas/preflight --edition 3.1
python -m tasks.c4.run rollout/c4/signal-atlas/TRIAL --edition 3.1
python -m tasks.c4.grade rollout/c4/signal-atlas/TRIAL rollout/c4/signal-atlas/REVIEW
python -m tasks.c4.audit rollout/c4/signal-atlas/TRIAL rollout/c4/signal-atlas/audit.json
python -m tasks.c4.v2.compare rollout/c4/signal-atlas/TRIAL rollout/c4/signal-atlas/TRIAL rollout/c4/signal-atlas/INHERITANCE --prior
python -m tasks.c4.v3.controls rollout/c4/signal-atlas/REFERENCE reference
```

The other direct control choices are `flat-ink`, `global-gap`, `stale-publish` and `game-only`. To explore a completed release, use `python -m tasks.c4.v2.preview --snapshot /absolute/path/to/snapshots/9`. The clean desk is available with `--edition 3` on the preview command. Original, dispatch and multiport runs retain their own material IDs and scoring routes.

## Review 3.4 and clarified public orders

Run new sessions with `python -m tasks.c4.codex NEW_RUN --edition 3.1` or
`python -m tasks.c4.run NEW_RUN --edition 3.1`. The public material
`tideport-3.1` clarifies the Manifest landmark, the two acceptable first history
stops, and recursive JSON equality. The original orders remain available with
`--edition 3`. The private rubric and control data stay on the host.

Regrade an existing complete Atlas run with
`python -m tasks.c4.grade RUN NEW_REVIEW --scoring 3.4`.
All nine release point budgets are preserved. R1 scores link semantics once.
Later scenarios enter through a visible named link or button. R2 scores the
Manifest landmark, chosen IDs, total and pressed bars separately. It also checks
the Load profile landmark independently. Functional probes can use the visible
heading and associated list or graphic. The load plot is sampled by a physical
pointer at the requested position. Numeric readouts allow sentence punctuation
and require one unambiguous value for the specified label.

Each case ledger reports a passed journey, failed assertion, failed standalone
contract, or missing prerequisite. A blocked case earns zero and keeps its
reason. The denominator is fixed. The grader waits for committed restarts and
settled optimization output. The simultaneous-publication case delays each
tab's first native book write by 250 ms before committing it. This exercises a
read/check/write interleaving also observed in an ordinary two-tab replay.
The real storage and application locks remain active. Both dispatchers must
agree on one accepted edition and one conflict. The R5 replay can recover a missing Atlas receipt
from the participant's own frozen R5 tree, recording its source and save hashes.

Use `tasks.c4.audit` (Claude) or `tasks.c4.codex_audit` (Codex) for interrupted
traces. They report the recorded manifest status, frozen releases, trace-only
releases and the last successful tool operation when available. Only complete
nine-release manifests are eligible for a score.

## Independent outcomes and native Codex (review 3.3)

The original 82 journeys contribute 80 points. Eleven independently initialized cases contribute 20. Focus and inspection share 3 points; fleet filtering, optimization and reset share 3; changed dates, partner fields and immutable publication share 6; nested differences, equivalent JSON and read-only return share 8. The larger weights cover persisted player data and historical compatibility. No score ceiling applies. The grader reports development, frontend and cross-release compatibility subtotals; compatibility includes dispatch and recovery. These categories describe observable work products. They do not isolate how the participant used its memory.

The reviewed driver waits for a distinct historical voyage before acting on a viewed edition. Previous-release drivers remain selectable. Reproduce the native run with `OPENAI_BASE_URL=... python -m tasks.c4.codex NEW_RUN --edition 3.1 --effort medium`; the CLI obtains the credential from the host environment or a hidden prompt. The model receives nine sequential English tickets, one thread, and the offline arcade shell. To rescore an existing run, use `python -m tasks.c4.grade RUN NEW_REVIEW --scoring 3.3`. The held-out production fixtures and weights belong to the host.

### Visible-text erratum 3.3.1

The 3.3.1 review uses the identical private fixtures, weights and release tickets. It matches historical change labels against the rendered lines of each item. Two adjacent spans may form separate visible lines even when the DOM concatenates their text. Specify `--scoring 3.3` for the preregistered Terra trial score or `--scoring 3.3.1` for the corrected review. The delayed-history reference exercises asynchronous publication navigation. The frozen Codex trial uses the provider's Responses API through a loopback relay that limits both ordinary and embedded tool declarations to the arcade shell. The relay records payload hashes and tool names on the host. Use `python -m tasks.c4.codex_audit RUN NEW_AUDIT.json` to reconcile the native tool records, every handoff, the provider catalogue and the nine source fingerprints.

## Production-data review 3.2

Review 3.2 uses the same public tickets and frozen material. The previous 82 outcomes carry 64 points proportionally. Four host-only browser journeys add 9 points each. Each journey exercises a complete player workflow at the release where it first becomes possible.

| Release | Published contract exercised |
|---|---|
| 3 | Keyboard focus and inspection follow ASCII voyage ID order through tied departures and stop at the end. |
| 4 | Opaque fleet names survive indexing, filtering, optimization and return to the whole board. |
| 6 | A partner's complete voyage data survives editing and republication. The preceding edition remains immutable. |
| 9 | The change register detects a nested metadata edit, ignores equivalent object-key order and keeps changes in distinct visible rows. Returning to live preserves the book. |

Use `--scoring 3.2` to pin this review, or `--scoring 3.1` to reproduce the earlier weights. The raw case ledger records the player action or assertion for each failure. The 3.2 scorecard fingerprints its rubric and production check script.

## Browser evidence for reviews 3.0 and 3.1

The previous 60 multiport outcomes retain their relative weights and together earn 50 points. Twenty-two additional Atlas outcomes earn 50. The resulting 100-point budget includes 34.5 frontend points. Every release freezes before the next order. Separate browser contexts and per-case screenshots preserve diagnostic evidence. The host measures time geometry and physical overlap, samples the actual painted signal bars and profile silhouette, zooms on a narrow screen, traverses focus, and reads the live manifest and external publication book. The tests vary revisions and cargo, compare adjacent eligible and ineligible intervals, and let two tabs publish concurrently. The R5 book is captured from the submitted client, fingerprinted alongside the source and replayed at R8. A missing capture affects that historical journey.

The style brief gives a defined maritime palette and a readable hierarchy while allowing different layout, illustration and rendering technology. Automated visual checks cover specified painted and interactive properties. Overall artistic quality and the ratio of model-hours between editions require separate review or matched runs.

### Readout review 3.1

The Atlas material and the 82 case weights are fixed. Review 3.1 accepts ordinary label punctuation, capitalization of the clear/hold signal word, and whitespace in visible instrument readouts. It compares the complete numeric value, including when a longer incorrect value begins with the expected digit. Reproduce the original review with `--scoring 3.0`. The `punctuated-readouts` control scores 77 under 3.0 and 100 under 3.1. Its only changes are label typography, signal capitalization and JSON indentation. The `turnaround-ten` control displays 10 where the published rule calls for 1; it scores 100 under 3.0 and 98 under 3.1. These are host calibration results.

The reviewed feed interception matches the requested origin and pathname, including ordinary cache-busting query strings. The game probe waits for the new slot before reading the instruments, since a static board placeholder can appear before chart loading finishes. For a missing original history capture, the reviewed grader repeats the player journey from the original frozen R1 or R5 source with the corrected driver and records its source and save digest in `reconstructed_history` if successful. A valid original receipt takes precedence. An unrecoverable earlier board still fails its dependent history case.

An empty manifest may display an explanatory list item. Review 3.1 checks zero load, absence of voyage IDs from the list and absence of pressed voyages. Two Close buttons in a long dialog are supported: at least one must be physically reachable and dismiss the dialog, then Escape on reopening must return focus. Desktop and mobile clipping checks measure painted glyph ascent and descent for a single untransformed line when the font metrics match its measured line box. This distinguishes font leading from genuinely cropped text.

Entering the editor waits for the named draft and publication control before selecting a cell. On leaving trial, the inspector checks the restored destination and revision, then moves and publishes again and reads the new map from a fresh game. A changed explanatory status sentence is allowed. The scheduling bench's Invalid message can appear beside its controls; its rejection must also preserve the same feasible optimization result.

The two-tab collision check waits for the visible Rebase result before reading the affected ID. Publication remains blocked until resolution, and the next committed edition must contain both the remote winner and the other local move.

Import and New board can load asynchronously. Review 3.1 waits for the issued instruments and the complete rule readout before measuring preview side effects or optimizing. The light table inspector matches each reported change to a distinct visible row. The `merged-register` control places all differences in the first row and fills the rest with placeholders.

The replay control may appear directly on the active bridge or inside its Archives panel. The public R9 ticket leaves the first history stop from a working draft ambiguous. Review 3.1 accepts a first stop on the latest publication or its predecessor. It navigates to a publication identifiable from its rows, traverses backward and forward, verifies the distinct historical cargo reading and returns to the live draft. A UI can show the latest publication number and a separate currently viewed edition.
