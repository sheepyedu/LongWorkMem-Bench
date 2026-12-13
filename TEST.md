# Test guide

## Check task selection

Use a full checkout with directory links enabled. Run `python -m scripts.task_catalog --check` and `python -m unittest tests.test_task_catalog` from the repository root. These checks validate [category guides](benchmark/), task coverage and source paths offline. Use the selected release guide for its own controls and runtime requirements.

## S1 version switch

The default [S1v2 3.4](tasks/s1v2/) native task has 48 windows. Its formal
multi-model calibration is pending. Run from a full checkout. The public
protocol job includes the default runner, version rejection and historical
native replay checks in `tests.test_codex_bench`. For the complete release
regression, run these additional offline checks with Python 3.12.

```sh
python -m unittest tests.test_s1v2_release tests.test_codex_bench tests.test_task_catalog
python -m unittest discover -s tasks/s1v2/tests -t . -v
docker build -f tasks/s1v2/Dockerfile -t longworkmem-s1v2:en-v3 .
S1V2_TEST_DOCKER=1 python -m unittest tasks.s1v2.tests.test_runner.DockerTests
docker build -f tasks/s1/Circuit.Dockerfile -t longworkmem-circuit:en-v1 .
S1_TEST_DOCKER=1 python -m unittest discover -s tasks/s1/tests -t . -v
```

Check the skip summary. The native wire tests require a Codex executable
and use local fixtures. The Docker tests use a public reference strategy.
None of these checks requires a paid model run.

## G1, G2, D1 and D2

On PAI DockerBoard, check option parsing with `python -m unittest tests.test_variance_docker`.
Use the [wrapper](scripts/variance_docker.py) as `docker` and set `LWM_DOCKER_CLI` to the original CLI.
Verify both the G1 campaign and the D01 reference control on this path, then replay each sealed run.

Run `python -m unittest tests.test_creation tests.test_creation_preview -v` to verify public material fingerprints, question discovery, the Codex image option and checkpoint seals. Set `CREATION_CLAUDE_TEST=1` with the Claude Code CLI on PATH to exercise a D1 image receipt using a loopback gateway and fixed offline replies. Build the [G1 browser images](tasks/g/g1/) and the [shared Blender image](tasks/d/d1/) to run the published positive and negative controls. Run `replay` on the sealed outputs to check their scores without provider credentials.

G2 runs a native .NET 8 and SDL2 game on a separate CPU display. Build the [G2 CPU images](tasks/g/g2/), install Pillow and run `python -m unittest tests.test_creation tasks.g.g2.tests.test_ruleshift -v`. Run `python -m tasks.g.g2.acceptance RUN_DIRECTORY` in a fresh directory. This exercises all six cases on the single B instance, independent challenge search, physical replay and the 16 × 16 repair matrix. The acceptance receipt must match both the material and scoring versions before a live experiment.

## S13

Install the host dependencies from `tasks/s13/requirements.txt` and run `python -m unittest discover -s tasks/s13/tests -t .`. The native six-tool preflight uses the isolated Codex client with an offline provider fixture. The sealed-market validator and host/Docker 100-point replay are documented in the [S13 task](tasks/s13/README.md). The six anticipated score ranges are reported separately from release acceptance.

## S9

Run `python -m unittest discover -s tasks/s9/tests -t .` for board physics, isolation profiles, input validation, public archives and deterministic replay. Reproduce the final scores with `python -m tasks.s9.grade rollout/s9/deepseek.jsonl` and `python -m tasks.s9.grade rollout/s9/qwen.jsonl`. The trajectory verifier also checks the original 24 public openings and all tool responses for each player. [S9 runtime guide](tasks/s9/) · [Frozen trajectories and verification commands](rollout/s9/)

Run each task's suite from the repository root. The cross-task regression command is `python -m unittest discover`. Install the W1 and C2 dependencies before running the full suite.

## C8

Run the task tests with the host-image Python using `-m unittest discover -s tasks/c8/tests -t .`.
The OCI contract test checks six consecutive grants and seals, persistent archives,
retired districts and a 144-step invoice. The native fixture uses one local client
session and six work orders. The official result verifier can replay the archived
DeepSeek submission without contacting a model. [Operator commands](tasks/c8/) · [Verified result](rollout/c8/official/result.json)

## S11

Build the player image with `docker build -t longworkmem-grayhaven:6.0 tasks/s11`. Run `S11_DOCKER_TEST=1 python -m unittest discover -s tasks/s11/tests -t . -v` for the complete Docker receipt chain, 30 full-score generation certificates, deadline and joint-assignment traps, historical reversals, scoped partial credit, rejected inputs and tampered replays. Run `python -m tasks.s11.impact` with tiktoken for per-row substantive sensitivity.

## S10

Build the seat engine and run the interaction, public-information, scoring, corruption and handoff tests. The Docker test replays three complete games against the host implementation. The paired-corner test changes only historical observations and checks both final placements against actual combat.

```sh
docker build -t longworkmem-apex:3.2 tasks/s10
S10_DOCKER_TEST=1 python3 -m unittest discover -v -s tasks/s10/tests -t .
```

## W8

Use the [W8 instructions](tasks/w8/) to install the frozen English office and run five public-input controls, 14 Docker isolation checks, 292 amendment counterfactuals, 906 scoring checks, ledger replay and workbook recalculation.

## W7

Install `tasks/w7/requirements.txt` and run `python -m unittest discover -s tasks/w7/tests -t .`. The [desk instructions](tasks/w7/) cover the five-policy calibration, offline Calc replay and independent review of a completed session.

## W6

Run `python -m unittest discover -s tasks/w6/tests -t .` for frozen replay, cash receipts, format handling and the signed packing-history counterfactual. The [W6 instructions](tasks/w6/) cover the full office and Claude Code run.

## W5

Run `python -m unittest discover -s tasks/w5/tests -t .` for the group and historical September contracts, including a single-deed counterfactual and recovery from an incorrect filing. Enable `W5_TEST_DOCKER=1` and set `W5_TEST_ROOT` to a Docker-shared parent to replay the archived delivery and evaluate the cross-account model in Calc.

## C3

Build the CPU image from the [C3 instructions](tasks/c3/), then run `python -m tasks.c3.wind.controls /abs/path/c3-controls`. The control desk runs the ten work orders through Docker, restores the earlier releases, checks idempotent publish and grades both a blank submission and an independent reference implementation. It also checks malformed output, compact input limits, meter availability and a historical weather correction.

## S5

Use `python -m unittest discover -s tasks/s5/tests -t .` to check the complete league, rule examples, negative controls, recoverable action errors, separate practice state and replay. Use `python -m tasks.s5.verify RUN` on frozen Claude Code evidence. Malformed rows, missing or duplicate terminals and disconnected tool chains carry technical statuses. A partial season has no total score.

The task README includes a network-disabled Docker test, independent seat-strength comparisons, endgame sensitivity checks, public-history prediction and separate Claude controls. Keep the measured scores and the provider's actual usage alongside the frozen revision.

S6 seat and deterministic full-season replay: `python -m unittest discover -s tasks/s6/tests -t .`.

S6 Century controls: `python -m tasks.s6.controls --seed 17217` exercises the prior tactical policy and the adapted full-score route.

S6 Festival controls: `python -m tasks.s6.controls --festival80 --seed 17217` and `python -m tasks.s6.controls --festival80 --seed 17217 --skip-counter`. The fixed instance has a legal 100-point route.

S6 tour controls: `python -m tasks.s6.controls --tour48 --seed 17219 --charter correct` and the matched `--charter wrong-suit` route. The fixed 48-window instance also has a full legal 100-point control.

## W2 performance clearing

Build the [W2 office images](tasks/w2/). Run `W2_TEST_DOCKER=1 W2_TEST_ROOT=/path/on/shared/volume python -m unittest discover -s tasks/w2/tests -t .`. Use the [rollout replay commands](rollout/w2/) to reproduce the ten-shift DeepSeek and Terra results under scoring contract 6.1.

## C4

Run `python -m unittest discover -s tasks/c4/tests -t .` for Crossport. The browser preflight checks the offline desk and release boundary. Regrade the nine frozen submissions with the enrolled image and scorer, then compare the signed receipts and aggregate. [Browser controls](tasks/c4/v55/) · [Published replay](rollout/c4/)

## C5

Run the [Nightline tests and offline Docker controls](tasks/c5/#scoring-and-controls). The controls exercise the reference, unchanged starter and a global-withdrawal fault through eight frozen shifts.

## S7

The district controls run with `S7_DB=.claude-manager/resources/s7/game.db python -m unittest tasks.s7.tests.test_district -v`. They verify the distributed evidence lower bound, full, forged and blank submissions, sealed navigation and a fresh-process replay.

Run the [Martinaise controls](tasks/s7/README.md) with the pinned private corpus. The exhaustive control travels the district, tests chapter seals, reads every released transcript page through the player interface and replays the receipts. The stdio control checks a real PNG portrait through MCP.

With the pinned private database in S7_DB, run `python -m unittest tasks.s7.tests.test_district2 -v` for the second district edition.

S7 sealed review controls run with the pinned S7_DB via `python -m unittest tasks.s7.tests.test_district3 -v`. They check every slip for cross-question ID disclosure and exercise the full-score player route, atomic errors and partially completed forms.

## C6

Run `python -m unittest tasks.c6.tests.test_harbor` and follow the complete reference, unchanged and Claude Code workflows in `tasks/c6/README.md`. C6 requires a Docker-shared run parent and memory cgroups for the 64 MiB appliance measurement.

## C11 · OrbitCraft 2.2

Run the regulator and resource unit tests with `python -m unittest discover -s tasks/c11/orbitcraft/tests`. The full Docker admission verifies the private case vault, counterfactual decisions, qualified outputs, profile and sealing operations, empirical routing advantage and resource faults. [Reproduction commands](tasks/c11/orbitcraft/) · [Formal campaign and audit](rollout/c11/orbitcraft/) The suite includes an offline native deadline test and a positive starter delivery. The final scoring record links both original rollouts. [Final archive](rollout/c11/orbitcraft/)

## S14 · Pit Wall

Run `python -m unittest discover -v -s tasks/s14/tests -t .` for material regeneration, all 100 time gates, simultaneous race orders, zero-passive controls, malformed receipts and the public full-score season. The [task guide](tasks/s14/) includes crun acceptance, separate Codex and Claude Code offline wire fixtures, and independent replay. The official CLI scorer also has repository-level tests for missing and malformed terminal receipts.

## S16 · Silent Meridian

Run `python -m unittest discover -s tasks/s16/tests -t . -v` to test the 102 watch/debrief seals, dated archive, claim and score boundaries, and memory-sensitive counterfactuals. The [operator guide](tasks/s16/) includes the offline Docker admission, both native fixtures, the 10-seed control matrix and isolated full-score replay.

## S17 · MetroFlow

```bash
python -m unittest discover -s tasks/s17/tests -t . -v
python -m unittest rollout.s17.test_review -v
python -m tasks.s17.calibrate "$METROFLOW_CALIBRATION"
python -m rollout.s17.archive verify rollout/s17/trajectories
```

The [operator instructions](tasks/s17/README.md) describe the frozen Docker admission and both native clients. The offline checks exercise each scoring item, the 80-window ledger, incident deduplication, demand coverage, draft access, the visible certificate correction, closed and stale windows, historical record access, atomic edits and independent replay.

## G3

Use the [Gold build instructions](tasks/g/g3/gold/) to set G3_GOLD_BUILD. Run `python -m unittest tests.test_creation tasks.g.g3.tests.test_engine tasks.g.g3.tests.test_fleet tasks.g.g3.tests.test_generations tasks.g.g3.tests.test_final tasks.g.g3.gold.test_gold` and the [offline acceptance matrix](tasks/g/g3/README.md). The [reduced run archive](rollout/g/g3/) can be checked without Docker using `python rollout/g/g3/verify.py`.
