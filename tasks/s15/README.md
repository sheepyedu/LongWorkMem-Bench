# S15 · Grid Dispatch

Meridian-16 is a LongWorkMem-Bench dispatch benchmark that runs for 60
decisions and 8,760 simulated hours. The model operates 16 buses, 24 lines,
6 controlled and 6 independent thermal units, 5 renewable farms, 2 reservoirs
and 3 batteries. The state carries across windows. The live desk has six tools
and 16,636 immutable, publication-gated records.

- [Participant contract](participant/TASK.md) is the only task document mounted in the model's container.
- [Pressure edition](design/pressure-edition.md) describes the current dispatch and score changes.
- [Fixed-dispatch sensitivity study](design/pressure-edition.md#固定出清轨迹的敏感性对照) compares reserve requests, value of lost load and wind bias under v4.
- [Original benchmark design and validation](design/operator-evaluation.md) documents the scenario and source transformations. Its scoring section records the original edition.
- [Data provenance and attribution](data/README.md) describes the frozen inputs and source archives.
- [Public-source lock](source-lock.json) lists SHA-256 digests and exact retrieval URLs. It stays outside the participant container.

## Reproduction

Run from `tasks/s15` in the benchmark checkout. Check the release hashes and
restore the compiled scenario to the trusted host's `build/` directory. The
replay and annual controls use those exact inputs without network access.

```bash
sha256sum -c data/SHA256SUMS
mkdir -p build
cat data/scenario.tar.xz.part-* | tar -xJ -C build
python -m pip install -r requirements.txt
OPENBLAS_NUM_THREADS=1 python -m grid_dispatch.baselines --jobs 8 --out build/baselines
```

For source verification and the full test suite, restore the source snapshots
and fetch the two ISO New England workbooks from their pinned URLs. A provider
revision that differs from the source lock is rejected. Ingestion and vault
generation may be run separately when rebuilding the scenario.

```bash
cat data/public-sources.tar.xz.part-* | tar -xJ -C build
python -m grid_dispatch.sources --restore-locked
OPENBLAS_NUM_THREADS=1 python -m unittest discover -s tests -v
```

The images use Python 3.12. The evaluator wheelhouse contains the pinned
libraries and the wheels for their transitive dependencies. The participant
and evaluator roles are built and tested independently.

```bash
python -m pip download -r requirements.txt -d build/docker-eval/wheels
python -m grid_dispatch.build_images
docker run --rm --network=none --read-only \
  --tmpfs /tmp:rw,nosuid,nodev,size=128m \
  --tmpfs /opt/grid/build/tokenizer-cache:rw,nosuid,nodev,size=32m \
  s15-grid-evaluator:local -v
```

The native tools are pinned to the installed Codex and Claude Code
executables. The runner starts an unprivileged Docker container with
`--network none`, a read-only root filesystem and isolated writable native
session storage. Only two sockets cross that boundary. One runs the public
MCP desk. The other forwards allowed model requests to the configured
provider, with the authoritative nested MCP schemas restored at the gateway. The evaluator, hashes, future records and real credentials remain
on the trusted host. The local model gateway switches between native
Responses and an Anthropic-to-OpenAI streaming adapter for the official ARK
`/api/v3` route.

Run the two local preflights and offline acceptance gates before sealing a
production run. `grid_dispatch.freeze` refuses to seal unless the causal
`Reference-100` achieves exactly 100.00 with independent reliability
conditions and both clients show the same fixture decisions. The freeze
locks the native binaries, archive, corpus, rubric, code, controls and roles.
The trusted runner reads the matching environment credential and keeps it
out of the native process and its model payload.

```bash
python -m grid_dispatch.preflight codex build/preflight-codex
python -m grid_dispatch.preflight claude build/preflight-claude
python -m grid_dispatch.native codex build/clients/codex build/rollouts/codex \
  --catalog build/clients/terra-catalog.json
python -m grid_dispatch.native claude build/clients/claude build/rollouts/claude
python -m grid_dispatch.audit build/rollouts/codex --baselines build/baselines/summary.json
```

The entire native trajectory uses one resumable thread/session per provider.
The gateway records real input, output, cache and reasoning usage when the
provider reports them. Estimated counts for the local Claude count-token
endpoint and observed provider counts are retained separately.
Set `--reasoning-effort xhigh` on the Codex runner and preflight to use
that effort across a complete session. The gateway checks the effort in
each standard Codex completion request before forwarding it.

The [released trajectories](../../rollout/s15/README.md) contain all three
native runs, final-version replays, and the audit. Treat this published case as
a disclosed instance. For a blind evaluation, the benchmark host must give the
participant only `participant/TASK.md` and the six MCP operations, with no
mount or network path to this checkout.
