# Operator tools

Run commands from the repository root. The [catalog](../benchmark/) lists the task-specific guides.

| Need | Entry point |
| --- | --- |
| Look up a release without model calls | `python -m scripts.task_catalog --show W12` |
| Validate task guides, paths and directory links | `python -m scripts.task_catalog --check` |
| Group committed sources into real folders | [Host-only ZIP export](export_task_sources.py) |
| Plan and monitor a fixed-instance batch | [Batch guide](../docs/operations/variance-batch.md) · [scheduler](variance_batch.py) |
| Share session slots for an appended task | [Queue extension](queue_extension.py) |
| Diagnose a deadline or a stalled run | [Deadline policy](../docs/operations/batch-timeouts.md) · [stall guide](../docs/operations/benchmark-stalls.md) |
| Audit the historical seven-task batch | [Acceptance checks](variance_acceptance.py) |
| Reproduce simulation design contrasts | [Audit script](simulation_design_audit.py) · [recorded observations](../docs/results/simulation-audit-20261213/) |

Batch launch, recovery and publication can affect live work. Check the target machine, run directory, resource budget and provider settings first. Keep credentials and full session data outside Git.
