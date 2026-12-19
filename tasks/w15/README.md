# W15 MedTrace long edition

[MedTrace v9](medtrace/v9/PROTOCOL.md) tests which evidence changes an outcome. [Historical replays and paired memory experiments](../../rollout/w15-v9/) · [Interactive joint report](../../rollout/w15-v9/report.html)

[MedTrace abc.v8](medtrace/v8/README.md) separates signed warrants from competing transfers and audits retained evidence against the original v7 decisions. [Offline controls and joint review](../../rollout/w15-v8/) · [Interactive report](../../rollout/w15-v8/report.html)

[MedTrace abc.v7](medtrace/v7/README.md) tests transit exposure, competing team reservations and corrections to actual prior postings. [Two full DS1017 runs](../../rollout/w15-v7/) · [Interactive report](../../rollout/w15-v7/report.html) · [Joint review](../../rollout/w15-v7/joint.html)

[MedTrace abc.v6](medtrace/v6/README.md) adds cross-period guarantees, conditional evidence and correction queues. [Two full DS1017 runs](../../rollout/w15-v6/README.md) · [Interactive report](../../rollout/w15-v6/report.html) · [W13 and W15 review](../../rollout/w15-v6/joint.html)

[MedTrace abc.v5](medtrace/v5/README.md) restores the full recall office and tests 720 independent scan counts across five service shifts. [Two DS1017 trials and replay data](../../rollout/w15-v5/) · [Interactive report](../../rollout/w15-v5/report.html)

[DS1017 repeat trials](../../rollout/w15-v4-1017/) · [DS1017 and DS1214 comparison across W13 and W15](../../rollout/w15-v4-1017/joint.html)

[MedTrace abc.v4](medtrace/v4/README.md) runs independent evidence collection and operations from the same shift opening. See the [two-run report](../../rollout/w15-v4/README.md) and [joint review](../../rollout/w15-v4/joint.html).

[MedTrace abc.v1](abc/README.md) adds an eleven-window, 130-point paired memory and decision track. The commands below reproduce the historical long edition.

MedTrace is an eleven-window benchmark for a simulated medical-device recall desk. The incoming executive opens the Day 3 handover and the first decision window together. The evaluator tracks 36 controlled lots, relabeled consignments and work-in-progress batches, along with hospital shortages, investigations and an 18-item dual-regulator inspection. Six later windows cover relabelled service returns, carrier closeout, assay independence, stock re-entry, service restoration and effectiveness review. The continuation has 60 operating dockets and 24 closing inquiries.

The benchmark uses fictional operating records and published archives. FDA event records describe reported events in the underlying public datasets. The simulated manufacturing and custody records govern the decisions for the fictional lots.

## Release files

Run these commands from `tasks/w15` to verify and unpack the release. The compiled corpus is ready for offline use after extraction.

```bash
sha256sum -c SHA256SUMS
cat data/sources.tar.xz.part-* | tar -xJf -
mkdir -p build/frozen-long
cat data/corpus.tar.xz.part-* | tar -xJf - -C build/frozen-long
sha256sum build/frozen-long/index.json
```

The index contains arbitration facts. The offline harness exposes the dated participant view and the read-only accepted commitments through `/desk`. [Published checks and scores](REVIEW.md) · [Original native trajectories](trajectories/README.md)

## Reproduce the offline gate

Use a system filesystem, Python 3.11 or later and locally available packages from `requirements-corpus.txt`. Source packages were fetched during construction. The lock records each request, the captured response checksum, the compressed checksum, the record identifiers and the accepted MAUDE text identifiers.

```bash
python3 -m medtrace.sources verify
python3 -m medtrace.corpus build/frozen-core
python3 -m medtrace.long_corpus build/frozen-core build/rebuilt-long
cmp build/rebuilt-long/corpus.sha256 build/frozen-long/corpus.sha256
python3 -m medtrace.gates corpus build/frozen-long
python3 -m unittest discover -s tests
```

The extended compiler verifies the original corpus against `core_corpus_lock.json` and retains its existing exhibit bytes. Additional literature and reference packets use distinct records from the same frozen public snapshots. The compiled index contains private arbitration facts for evaluation. Only the chronological projection reaches the participant.

The optional `sources capture` command is for a new public snapshot. It requires network access and an empty lock destination. `capture --resume` can finish an interrupted build-time fetch. Existing locks are immutable.

On hosts with read-only cgroups, copy a local Python base root, `crun` and static `rg` into the system-disk runtime. Supply `--library` once per runtime library that the selected binary needs. The participant root receives the projected desk. The evaluator root receives the frozen evaluator and sources. Both have separate network, PID, mount, user, IPC and UTS namespaces.

```bash
python3 -m medtrace.isolation --base-rootfs /system/python-rootfs \
  --crun /system/bin/crun --rg /system/bin/rg
```

On a host with writable cgroups and a working Docker daemon, prepare `build/runtime/rg` and build each target against a preloaded base image. The Dockerfile shares the offline base between the two targets.

```bash
docker build --network=none --pull=false --target participant -t w15-medtrace-participant:local .
docker build --network=none --pull=false --target evaluator -t w15-medtrace-evaluator:local .
```

Run each installed native CLI once against the local fixture. These tests cover tool discovery, read-only projections, persistent paths, optional pallet arguments, syntax retries and continuation across all eleven windows.

```bash
python3 -m medtrace.native_preflight codex /absolute/bin/codex build/frozen-long build/preflight/codex
python3 -m medtrace.native_preflight claude /absolute/bin/claude build/frozen-long build/preflight/claude
python3 -m medtrace.gates verify build/frozen-long build/preflight build/offline-gate.json
```

The report exposes the core and continuation scores separately. The combined score weights the two stages by the number of windows, five and six. Restoration quantities can depend on an earlier accepted authorization for the same originating lot. Closing reviews compare the signed actions with the original records, including their scope and quantities.

The core scoring gate uses eight reproducible offline strategies. `summary_only_llm` and `frontier_ad_hoc` use deterministic benchmark fixtures. The sliding-window baseline uses only the exhibit references published in the current window. Its result characterizes this strategy and corpus. Continuation calibration checks an omission fixture, lock-only and current-window-only strategies, and an evidence-complete oracle.

## Blind runs and replay

The blind harness requires a passing gate for the exact clean Git commit and corpus checksums. Run each native CLI in its own session and output directory. The native process has a loopback-only interface. A host gateway forwards model requests and keeps the provider credentials in the parent harness process. The shell, source data, decision tools and grader operate locally. The provider-facing endpoint for Claude Code is Ark's Anthropic-compatible route. Client-native continuation and compaction use the installed defaults. Codex uses the installed Terra catalog with direct MCP and the standard Responses wire format so both clients receive the same desk tools.

```bash
python3 -m medtrace.native codex /absolute/bin/codex build/frozen-long build/run-codex --gate build/offline-gate.json
python3 -m medtrace.native claude /absolute/bin/claude build/frozen-long build/run-claude --gate build/offline-gate.json
python3 -m medtrace.audit build/frozen-long build/run-codex build/offline-gate.json
python3 -m medtrace.audit build/frozen-long build/run-claude build/offline-gate.json
```

The harness expects the corresponding credential in its process environment. Requests and responses are archived without authorization headers. `gateway.jsonl` records each model URI, round and timestamp. The output includes native rollouts, full gateway bodies, tool exchanges, raw and normalized decisions, the state-transition journal and the replay audit. The participant handoff is in `participant/TASK_CONTRACT.md`.
