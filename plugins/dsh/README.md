# DeepSeek Harness benchmark runner

C5 uses one DSH session for all eight shifts. The benchmark opens each work order, executes `nightline_shell` in the C5 Docker desk, verifies the native tool receipts, and seals each completed shift. The original C5 grader reads those snapshots.

## Run C5

From the repository root, install the optional dependencies with Python 3.12 and build the C5 image.

```sh
python -m pip install -r plugins/dsh/requirements.txt
docker build -t longworkmem-nightline:1 -f tasks/c5/Dockerfile tasks/c5
```

Make `DEEPSEEK_API_KEY` available in the launch environment. Set `MODEL_A` to a model offered by the official route. Choose a fresh run path visible to Docker.

```sh
python -m plugins.dsh c5 runs/c5-quick --provider deepseek-official --model "$MODEL_A" --stop-after 2
python -m plugins.dsh c5 runs/c5-a --provider deepseek-official --model "$MODEL_A"
python -m tasks.c5.grade runs/c5-a
```

A two-shift run leaves two sealed snapshots for inspection. The grader accepts eight sealed shifts. Use `--max-tokens` for a shared output limit and `--effort` for a reasoning level supported by the selected model.
If the image tag has moved since the run, pass the recorded Docker image ID to the grader with `--image`.

## Add an API model

Copy [the provider example](providers.example.patch.yml) to `providers.patch.yml`. Substitute the endpoint, key variable name, model ID, and actual context and output limits. Set `MODEL_B` and export the credential under the name given by `apiKeyEnv`. The model must support streamed native tool calls.

```sh
python -m plugins.dsh c5 runs/c5-b --provider lab-chat --model "$MODEL_B" --providers providers.patch.yml
python -m tasks.c5.grade runs/c5-b
```

To add a model on the same route, add an entry under `models`. To add another task, supply its prompt, tool declarations, dispatcher and a turn loop that owns the handoff and seal. The C5 wiring is in [the CLI entry point](__main__.py).

## Inspect a run

| File in `RUN/dsh/` | Contents |
|---|---|
| `run.json` | Runtime and task versions, image ID, configuration fingerprint, requested route, run outcome and request totals |
| `events.jsonl` | Native DSH events grouped by shift |
| `requests.jsonl` | Each observed DSH model request, purpose, elapsed time, budget, reported response model and token usage |
| `calls.jsonl` | Tool arguments and the corresponding Docker results, keyed by session, shift and call ID |

Token totals are available when all observed requests provide the relevant field. An all-zero usage record is treated as unavailable because the pinned adapters can emit zeros when a provider omits usage. Response model IDs depend on provider metadata, so the recorded route and requested ID identify every run.

Generate a Markdown comparison from two or more local run directories. The command uses each recorded Docker image for scoring. Add `--verify` to replay each complete run twice and require equality across all scored checks. The table shows progress and usage for short or interrupted runs.

```sh
python -m plugins.dsh.compare runs/c5-a runs/c5-b --verify
```

The integration suite drives the bundled runtime with loopback Messages and Chat Completions fixtures. Set `DSH_TEST_DOCKER=1` to exercise the real Docker desk and additionally set `DSH_TEST_FULL=1` for the eight-shift regrade.

```sh
python -m unittest -v tests.test_dsh_integration
```
