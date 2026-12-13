# Fixed-instance variance batch

[Project guide](../../) · [Scheduler](../../scripts/variance_batch.py) · [Timeouts](batch-timeouts.md) · [Historical diagnostics](../results/qwen-flash-variance-20261129/)

## Scope

A fresh default batch schedules 16 repetitions for each of 13 tasks, covering **208 slots** with up to eight workers. The scheduler rotates W1, W4, C1, C2, S4, S5, C3, S6, W2, W5, W6, S7 and C7.

[S1v2 3.4](../../tasks/s1v2/) requires a native Codex tool session. Run it separately. Historical 224-slot batches include the earlier 80-window S1 edition. Existing batches may have different task sets. Use their stored revisions and status snapshots to interpret them.

Inspect the planned queue locally before launching.

```sh
python -c 'from scripts.variance_batch import jobs; from collections import Counter; print(Counter(t for t, _ in jobs()))'
```

## Prerequisites

Use Python 3.12, the Claude CLI and the Docker environment in each [task guide](../../benchmark/). Install the W1 and C2 requirements and the dependencies of each additional task. Prepare the required images, writable run and temporary directories and a working LibreOffice Calc installation for W1. A sandboxed Calc wrapper may be selected through `W1_SOFFICE`.

The [launcher](../../scripts/variance_launch.sh) checks a subset of the dependencies and expects `qwen38-flash-next-fp8` at `LWM_QWEN_BASE` (default `http://127.0.0.1:19148/v1`). [C7](../../tasks/c7/) needs validated native CPU controls in `LWM_C7_CONTROLS`. Its slots stay queued if the controls are unavailable.

On PAI DockerBoard, follow the [managed Docker checks](../../TEST.md) and verify isolation before starting. Confirm the resource allocation and provider budget. Running the launcher sends model requests.

## Launch and inspect

```sh
scripts/variance_launch.sh /path/to/shared/en-qwen-batch
python -m scripts.variance_batch status /path/to/shared/en-qwen-batch
```

Each numbered workspace keeps its trace and grade. Only valid scores enter dispersion statistics. Read the recorded failures before retrying. The command below waits for the batch lock and preserves the existing artifacts when retrying setup failures with no provider request record.

```sh
python -m scripts.variance_batch run /path/to/shared/en-qwen-batch --retry-setup-failures
```

Use `python -m scripts.variance_batch run --help` to review recovery modes and deadlines.
