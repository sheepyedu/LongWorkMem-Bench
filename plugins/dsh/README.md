# Optional DeepSeek Harness entry points

The DSH bridge supports the current creation suites and a standalone C5
Nightline adapter. It shares the same eight English tickets, snapshots,
Docker desk and grader as the [C5 Codex entry point](../../tasks/c5/).
The official runner remains unchanged by default.

## Nightline

Use Python 3.12, Docker and a fresh run directory on a disk visible to the
Docker daemon. Install the optional SDK for live runs and build the C5 image.

```sh
python -m pip install -r plugins/dsh/requirements.txt
docker build -t longworkmem-nightline:1 -f tasks/c5/Dockerfile tasks/c5
```

To start a live run, provide `DEEPSEEK_API_KEY` in the process environment
and set `MODEL` to an authorized model. Each live command can incur provider
charges. A short run leaves its sealed snapshots available for inspection.

```sh
python -m plugins.dsh c5 runs/c5-short --provider deepseek-official --model "$MODEL" --stop-after 2
python -m plugins.dsh c5 runs/c5-full --provider deepseek-official --model "$MODEL"
```

For an alternate provider, pass `--provider NAME --providers /private/route.yml`
using the [example schema](providers.example.patch.yml). The profile names
a credential environment variable in `apiKeyEnv`. Keep credentials and run
records outside the repository. The model must support streamed tool calls.

Replay and comparison work offline with trusted run directories and the
original local Docker image ID. Complete runs require eight seals and one
continuous session. Replay verifies each issued ticket against the public
generator, matches each prompt and tool receipt, and invokes the C5 grader.
Comparison leaves missing measurements blank (shown as a dash), keeps a
valid zero and uses `--verify` to compare every check from two regrades.

```sh
python -m plugins.dsh c5 runs/c5-full --replay
python -m plugins.dsh.compare runs/c5-short runs/c5-full --verify
python -m unittest discover -s plugins/dsh/tests -v
DSH_C5_DOCKER_TEST=1 python -m unittest discover -s plugins/dsh/tests -v
```

The Docker test runs the unmodified starter with synthetic turn events
through actual handovers and grading. It makes no model requests.

## Creation tasks and historical paths

The [creation runner](../../tasks/creation/run.py) selects DSH with
`--harness dsh` on its `live` command. Inspect the task-specific CLI from
the repository root. The legacy module paths moved under the track package.

| Historical module | Current command |
| --- | --- |
| `tasks.g1.run` | `python -m tasks.g.g1.run --help` |
| `tasks.d1.run` | `python -m tasks.d.d1.run --help` |
| `tasks.d2.run` | `python -m tasks.d.d2.run --help` |

The [historical branch snapshot](https://github.com/sheepyedu/LongWorkMem-Bench/tree/4a82af93e378903e7f88154a860567c5c7f2de8e)
contains additional experimental task adapters and a separate batch
scheduler. Those adapters depend on interfaces from that checkout. The
current `python -m plugins.dsh` CLI accepts C5 only.
