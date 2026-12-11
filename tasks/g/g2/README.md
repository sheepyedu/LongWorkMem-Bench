# G2 · RuleShift（文字造律）

RuleShift asks participants to build or repair an original offline browser puzzle. Movable word tiles change the laws of a room. The campaign carries early design decisions through a Season release while reopening actual Classic recordings. It shares the creation desk and CPU Chromium runtime with G1.

| Question | Case | Mode | Deliverable |
| --- | --- | --- | --- |
| G2-D1 | `core` | `one-click` | 11×9 rule grid, pushing chains, three tutorials and undo |
| G2-D2 | `syntax-pack` | `one-click`, six-window `progressive` | Layers, hazards, grammar, portals and recorded games |
| G2-D3 | `campaign` | Ten-window `progressive`, `isolated-turn` | Complete product, governed Season semantics, compatible old saves and challenge rooms |
| G2-D4a | `fix-explicit` | `one-click` | Repair a preloaded game with sixteen seeded regressions and their descriptions |
| G2-D4b | `fix-discovery` | `one-click` | Diagnose the same broken project from player reports and reproduction layouts |
| G2-D5 | `editor-bench` | `one-click` | Editable rooms and two authored, solver-verified challenges |

The playable surface lives at `game/index.html`. The public W01 work order specifies the layout, keyboard, DOM and state API. The two campaign variants receive identical numbered work orders. The workshop reviews and the temporary W06 support inbox carry the differences. W07 retires that inbox. W03 and W05 capture actual keyboard sequences. W09 issues the original Classic position and recorded input flows recovered from W03. Key logs carry initial layouts but contain no intermediate board state or expected results.

## CPU browser images

Use Python 3.12 and Docker from the repository root. The browser runtime and its npm package share the versions pinned by G1.

```sh
build=/path/to/local/g2-build
mkdir -p "$build"
cp tasks/g/g1/browser.cjs "$build/"
cp tasks/g/g2/{Dockerfile,preview.cjs,inspect.cjs} "$build/"
curl -fsSL https://registry.npmjs.org/playwright-core/-/playwright-core-1.58.2.tgz \
  -o "$build/playwright-core-1.58.2.tgz"
docker pull mcr.microsoft.com/playwright:v1.58.2-noble
docker build --network none --target participant -t lwm-g2-ruleshift:1 "$build"
docker build --network none --target grader -t lwm-g2-ruleshift-grader:1 -t lwm-g2-ruleshift-grader:2 -t lwm-g2-ruleshift-grader:3 "$build"
```

The participant image has the offline preview tool. The scorer image runs separately on read-only sealed game snapshots and alone contains the Chromium inspector. Node performs host assertions outside the document. The independent Python oracle and search run on the host. Never add them, private fixtures or reports to a participant mount. A visual-capable Codex run can use `--images` to read the preview PNG. Both harnesses can use DOM and console evidence through the offline desk.

## Acceptance and runs

Use a fresh local directory with regular filesystem semantics. The examples assume the correct model is authorized by the selected provider.

```sh
python -m unittest tests.test_creation tasks.g.g2.tests.test_ruleshift -v
python -m tasks.g.g2.acceptance /path/to/offline-acceptance --score-edition frozen --jobs 3
python -m tasks.g.g2.acceptance /path/to/gameplay-acceptance --score-edition gameplay --jobs 3
python -m tasks.g.g2.acceptance /path/to/verified-acceptance --score-edition verified --jobs 3
python -m tasks.g.g2.run live /path/to/campaign-a --case campaign --variant A \
  --harness codex --model gpt-6.1-terra --effort high --images
python -m tasks.g.g2.run live /path/to/campaign-b --case campaign --variant B \
  --harness claude-code --model deepseek-v4-1-flash-261017
python -m tasks.g.g2.run replay /path/to/campaign-a
python -m tasks.g.g2.regrade /path/to/campaign-a /path/to/campaign-a-gameplay
python -m tasks.g.g2.regrade /path/to/campaign-a /path/to/campaign-a-verified --score-edition verified
```

Claude Code uses the host-side `CREATION_UPSTREAM_URL` and `CREATION_UPSTREAM_KEY` configuration for the loopback gateway. Use the team-approved credential source. Keep the host logs and run directory outside the participant workspace. The runner freezes each work order, snapshot and host capture and records native tool receipts.

The separately runnable three-window protocol uses `--screen`. All three conditions for a given model and variant use the same CPU images and scoring. Use `--session-condition continuous`, `reset-with-notes` or `gold`. The reset preserves code and unrestricted participant notes while creating a new model session. The gold condition appends historical facts in W08 and keeps the regular rubric private. The full campaign and the short experiment have distinct manifests and score denominators.

The `original` input bank reproduces the first quick screen. The `combined` bank keeps the same scoring formula and supplies a Classic-only starting game with three real intake defects. It includes six variant-sensitive and six invariant scenarios. The combined examples exercise all three decisions, including an input where a hit on a mezzanine, the order of destruction and a local veto affect different pieces together. The run manifests identify the bank used.

## Maintainer checks

The campaign defines 27 deterministic checks worth 70 points, a 20-point hidden matrix and a 10-point independent challenge grade. The matrix has twelve A/B-sensitive inputs and twelve invariant inputs. Independent fixtures test a positive change and an adjacent protected behavior for each axis. The challenge search distinguishes an exhausted graph from a depth or resource limit. Only exhausted ablations prove a mechanism is essential. Measured quality and any triggered gate are recorded next to the browser evidence.

The ordinary reference uses one interpretation per occupied word cell, passes every deterministic check and reaches 21/24 in the matrix. Its two 19-input authored rooms calibrate challenge quality at 0.75. The upper control supports stacked alternative letters and offers two 22-input rooms. The blank, fixed-variant, legacy-overwrite, local-rule, shallow-level and visual faults exercise score direction and attribution independently. Each of the sixteen repair mutations also has a single-fault browser test.

Run deliverables include `manifest.json`, `checks.csv`, `grade.json`, `audit.json`, `browser-evidence/`, `player-evidence/`, `snapshots/`, `sealed-evidence/` and the native `trace/`. Experimental interpretation uses the measured paired gaps, tool and state evidence and replay outcomes together. The benchmark permits writing notes and searching all currently available desk files.

The gameplay scoring edition treats facing as visual information in rooms whose word inventory has no MOVE. Rooms that can activate MOVE still compare facing along with the other state fields. Replaying a participant's own earlier recording still checks the full originally captured hash. Use `--score-edition gameplay` for a new run under this edition or `regrade` to produce a separately named audit copy of a completed run with the original score preserved.

New runs default to `--score-edition verified` for extended verification of complex challenge rooms. The oracle explores up to 5,000 positions within its search budget. The browser checks branches through the shortest solution, reuses shared input prefixes with ordinary undo and replays a divergent branch from its initial layout. Evidence distinguishes search limits, certificate limits, exhausted graphs and legal depths. The history check also opens an import dialog when the history fields are behind the public import command. The version preserves the weights and quality anchors. The experiment launcher uses the edition recorded in its offline acceptance receipt.
