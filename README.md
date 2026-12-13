# LongWorkMem-Bench

[中文指南](README.zh-CN.md) · [Task catalog](benchmark/) · [Test guide](TEST.md) · [Results and replay](rollout/) · [Evaluation protocol](docs/protocol.md)

LongWorkMem-Bench evaluates how well an agent carries decisions, constraints and unfinished work across a long session. Each task advances one day, shift or turn at a time. The host checks the resulting deliveries against the rules and evidence available at each deadline.

For new formal runs, use a [Linux x86-64 host and native images](docs/operations/linux-acceptance.md). Run `python -m scripts.linux_preflight` before task-specific admission. Keep prior ARM64 measurements in their original cohorts. We no longer support macOS workers.

## Choose a task

The [catalog](benchmark/) contains **73 entries across five categories**. Each category lists the source directory, guide, material or scoring edition and evidence for each selection. The participant-facing tasks use English.

| Category | Entries | What carries forward |
| --- | ---: | --- |
| [Work](benchmark/work/) | 16 | Contract terms, dated approvals, liabilities and corrections across business cycles |
| [Code](benchmark/code/) | 18 | Services and programs that must satisfy new requirements while preserving earlier contracts |
| [Simulation](benchmark/simulation/) | 17 | Decisions and resource constraints across a season, campaign or series of hearings |
| [3D design](benchmark/design/) | 17 | Editable scenes, assets and art direction across production checkpoints |
| [Game development](benchmark/game/) | 5 | Playable releases, engine behavior and compatibility across changes |

Use the named entries for [C11 MetaSolver](tasks/c11/) and [C11 OrbitCraft](tasks/c11/orbitcraft/). [W12](tasks/w12/) is archived. [W13](tasks/w13/) links to its external release. No W14 task is present in this repository. In 3D design, select a question by its two-digit ID, such as [D09](tasks/d/d1/questions/d09/).

## Inspect a release locally

From the repository root, run these commands with Python 3.12. Browsing the catalog uses the standard library and makes no model requests.

```sh
python -m scripts.task_catalog --category simulation
python -m scripts.task_catalog --show S15
python -m scripts.task_catalog --show C11
```

1. Open the selected guide and check its dependencies, runtime, image tags and admission tests. For example, [S1](tasks/s1v2/) uses an isolated equipment desk, while [C7](tasks/c7/) requires native CPU calibration.
2. Run the task's offline controls and [regression tests](TEST.md) before starting a model session. Use the working directory specified in the guide. Default to the repository root when none is given.
3. Give each run a fresh output directory. Record the Git commit, image identity, task edition, scoring version and seed. Keep model credentials on the host and expose only the specified participant workspace.
4. Use the [rollout index](rollout/) to find archived scores and replay procedures. Match the original manifest when reproducing a score. Record any new scoring pass separately.

## Repository map

| Location | Purpose |
| --- | --- |
| [benchmark/](benchmark/) | Selected releases, grouped by category, with links into the source tree |
| [tasks/](tasks/) | Runtime packages, public interfaces, grading code and task-specific tests |
| [scripts/](scripts/) | Catalog checks, orchestration, recovery and audit tools |
| [tests/](tests/) | Cross-task tests, frozen material checks and release regressions |
| [rollout/](rollout/) · [docs/results/](docs/results/) | Published evidence, diagnostics and replay instructions |
| [docs/](docs/) | [Variance batches](docs/operations/variance-batch.md), deadlines and recovery |
| [docs/design/](docs/design/) · [docs/work-task-design.md](docs/work-task-design.md) | Design proposals and authoring guidance |

## S1 release and replay

**S1 now defaults to [S1v2 3.4](tasks/s1v2/), pending formal multi-model calibration.** The 48-window desk comes from [#41](https://github.com/sheepyedu/LongWorkMem-Bench/pull/41). It requires four native Codex tools. Run it separately from the [Qwen variance batch](docs/operations/variance-batch.md). The [earlier 80-window edition](tasks/s1/) remains available for historical replay. Keep results from the two protocols separate.

Use `python -m scripts.task_catalog --show S1` to inspect the current release. Replay either native edition with `python -m tasks.codex_bench s1 RUN --replay`, replacing `RUN` with a recorded run directory.

## Authoring and scoring

Freeze evidence at each deadline and verify that an earlier decision changes a later outcome. Score the submitted work. Report tokens, cache use, request count, time and observed compactions separately. Keep historical editions replayable whenever a change affects public materials, handovers or scoring.

[Design candidates](docs/design/session-candidates.md) · [Work authoring](.agent/skills/work-bench/SKILL.md) · [Code authoring](.agent/skills/code-bench/SKILL.md) · [Simulation authoring](.agent/skills/situation-bench/SKILL.md)
