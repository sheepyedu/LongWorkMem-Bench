# Documentation

[Project guide](../) · [Task catalog](../benchmark/) · [Test guide](../TEST.md)

## Run and replay

1. Start with the [evaluation protocol](protocol.md) and the selected [release guide](../benchmark/).
2. For a multi-run experiment, read the [variance batch guide](operations/variance-batch.md) and [wall-clock policy](operations/batch-timeouts.md).
3. Compare results against the [rollout index](../rollout/) using the recorded task, image, scoring edition and seed.

## Interpret results

- [Results and audits](results/) contains task-specific analyses. The [simulation review](results/simulation-audit-20261213/) separates diagnostic controls from formal scores.
- [Historical variance diagnostics](results/qwen-flash-variance-20261129/) and [replay notes](operations/2026-12-03-qwen-replay.md) describe earlier campaigns. Preserve their original task counts.
- For interrupted sessions, see [stall diagnosis](operations/benchmark-stalls.md) and the [C9 context window notes](operations/c9-context-window.md).

## Develop a task

Use the [authoring guidance](work-task-design.md), [candidate designs](design/session-candidates.md) and [design notes](design/). Follow the [catalog update steps](../benchmark/) when publishing a release. Proposals can precede a runnable task.
