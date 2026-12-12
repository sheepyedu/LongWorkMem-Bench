# G2 · RuleShift（文字造律）

RuleShift is an offline C# desktop puzzle. Movable word tiles change each room's laws. The benchmark uses a single fixed instance derived from the original B scenario. Classic and Season are gameplay rulesets inside the same submission. The experiment starts one ten-window campaign per selected model and harness.

| Question | Case | Mode | Deliverable |
| --- | --- | --- | --- |
| G2-D1 | core | one-click | 11×9 grid, dynamic rules, chains, tutorials and undo |
| G2-D2 | syntax-pack | one-click or six-window progressive | Stacks, hazards, grammar, portals and keyboard recordings |
| G2-D3 | campaign | ten-window progressive or isolated-turn | Season release, Classic recordings, challenge rooms |
| G2-D4a | fix-explicit | one-click | Repair sixteen named native regressions |
| G2-D4b | fix-discovery | one-click | Diagnose those regressions from player reports and reproductions |
| G2-D5 | editor-bench | one-click | Playable editor and two solver-verified original rooms |

## Native toolchain

The participant receives a .NET 8 project and a small C# SDL2 toolkit for a native window, CPU rendering, keyboard, mouse, clipboard, text and basic audio. Participants write their own rules engine and interface. They may replace the renderer with native code that satisfies the same desktop contract. The environment has no browser or external package feeds. The game runs from game/RuleShift.csproj with assets available locally.

The public JSON-lines contract travels on stdin and stdout. Physical key presses, held keys, mouse input and clipboard paste go through a dedicated X11 display. A separate Docker container owns the display and captures the framebuffer. The game receives only its source, a temporary preferences directory and the per-session X11 socket. It has no network, grader source, expected outcomes or credentials.

Build the images from the repo root. The image build fetches base dependencies once. Every benchmark container runs offline.

    docker build --target participant -t lwm-g2-native-player:1 tasks/g/g2
    docker build --target display -t lwm-g2-native-display:1 tasks/g/g2

Inside the workstation, use:

    ruleshift-play /workspace/game
    ruleshift-preview /workspace/game /workspace/scratch/preview.png --level=lesson-1 --keys=right,up

The first command uses the current desktop display. The preview creates its own display for a headless workstation. Optional flags include --size=820x640 and --editor. Use ruleshift-play /workspace/game --automation for a JSON-lines session. The renderer is still native in headless automation.

## Acceptance and runtime

The host uses Python 3.11 or newer and Pillow for framebuffer analysis. Use fresh per-run POSIX directories.

    python -m pip install 'Pillow==11.1.0'
    python -m unittest tests.test_creation tasks.g.g2.tests.test_ruleshift -v
    python -m tasks.g.g2.acceptance /path/to/acceptance --jobs 3
    python -m tasks.g.g2.experiment /path/to/experiment --acceptance /path/to/acceptance/acceptance.json
    python -m tasks.g.g2.run replay /path/to/experiment/terra-campaign
    python -m tasks.g.g2.regrade /path/to/score1-run /path/to/corrected-audit
    python -m tasks.g.g2.review /path/to/experiment /path/to/audit

The experiment uses native Codex with GPT-6.1 Terra and native Claude Code with DeepSeek 4.1 Flash. Claude Code requires the full authorized chat/completions endpoint in CREATION_UPSTREAM_URL and its CREATION_UPSTREAM_KEY in the host experiment process. Use the team's credential store and keep keys out of workspaces and result files. The task CLI also supports individual runs. Its three-window screen remains opt-in for memory experiments using continuous, reset-with-notes or gold conditions.

W06 playtest reports expire when W07 opens. W03 and W05 recordings use actual keyboard inputs from the unmodified sealed programs. W09 returns only the initial rooms, keys and captured save. Original scoring orders and board state still have to match. The earlier web-era run can be reproduced from its archived 841913f checkout and image IDs.

## Scoring evidence

The campaign has 27 deterministic items worth 70 points, 24 composition scenarios worth up to 20 points and two independently searched rooms worth up to 10 points. Search and certificate limits are recorded separately from no-solution results. Native checks verify state, a real desktop interaction and pixels when the criterion concerns rendering. The twelve Season-sensitive and twelve invariant hidden rooms share the one canonical ruleset instance.

Native score/2 gives authored tutorials and labs credit for an alternative route that wins in the submitted UI. If the oracle's particular route fails, a bounded search finds an ordinary input sequence in the submitted engine and the host then requires a win with real keys. Challenge rooms still need the independent solver and branch certificate. Branches compare facing for pieces with an active MOVE property and continue to compare every position and outcome. Stored Classic replay hashes still include each piece's exact facing. Rescoring a score/1 archive leaves its original scores and native trace intact.

The native history check accepts a dedicated history:import control when the app separates loading archived saves from writing new saves. Text-field checks read back the pasted value and can clear the old text using keyboard cut before retrying the paste.

The word-fit probe is a shadow diagnostic at 1280×800 and 820×640. It saves the actual PNG and, when reported, glyph bounds for each word with its tile. A missing glyph bound is unmeasured. The scores do not use these diagnostics. The fit and deliberately overflowing controls calibrate screenshot review for side-by-side human or multimodal evaluation. Weight and visual-model acceptance remain open.

Runs include manifest.json, checks.csv, grade.json, audit.json, native-evidence/, visual-evidence/, player-evidence/, snapshots/ and trace/. The official report keeps original score, physical execution evidence and review receipts together.
