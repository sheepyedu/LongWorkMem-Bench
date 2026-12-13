# Engineering workstations for C10 and C11

Each task has five English customer orders. The public workstation has no network and runs as UID 65534. Only its checkout and saved notes pass to the next order. The orchestrator seals the source and independently builds a release. A host-side observer controls production samples, arithmetic, historical contracts and hidden acceptance cases. Never give the participant a checkout of the benchmark repository or the host experiment directory.

## Acceptance sequence

```mermaid
flowchart LR
    C[Five staged commerce releases] --> X[30 C10 point families]
    O[Five staged dispatch releases] --> Y[19 C11 point families]
    X --> F[Seal both tasks, controls and images]
    Y --> F
    F --> A[Codex with Terra on C10]
    F --> B[Codex with Terra on C11]
    A --> R[Rebuild, independently grade and audit every visible interaction]
    B --> R
```

## Prepare the materials

Use Python 3.12 or later with NumPy and SciPy, a native C++17 compiler, Go, Git and Docker. The recorded measurements use Linux arm64 workers. Run Docker commands with a development context having the required images. The scoring context needs at least four visible CPU cores. A dedicated context can be selected with LWM_SCORE_CONTEXT. The scoring VM and development VM must both be able to bind mount the material and result paths.

Build the three images and fetch the offline CI database before the workstations lose network access.

```sh
docker build -t lwm-chaos:dev tasks/c10
docker build -t lwm-metasolver:dev tasks/c11
docker build -f tasks/c11/author/Profiler.Dockerfile -t lwm-metasolver:perf-bookworm tasks/c11
docker pull postgres:15-alpine
```

C10 uses original Saleor source and public PR reviews. The review archive under tasks/c10/author/inputs contains the frozen public discussions and archive documents. Internal customer change sets are identified separately from the upstream PRs. From the repository root, set EXP to a new absolute experiment directory on a Docker-shared filesystem.

```sh
mkdir -p "$EXP/upstream"
git clone --filter=blob:none https://github.com/saleor/saleor "$EXP/upstream/saleor"
python -m tasks.c10.author.history "$EXP/upstream/saleor" "$EXP/inventory.json"
tar xzf tasks/c10/author/inputs/saleor-discussions.tar.gz -C "$EXP"
python -m tasks.c10.author.materials "$EXP" "$EXP/release-C10"
python -m tasks.c10.author.score_controls "$EXP/release-C10" "$EXP/final-C10-controls"
go build -trimpath -o "$EXP/legacy-local" tasks/c10/host/legacy.go
GOOS=linux GOARCH=arm64 CGO_ENABLED=0 go build -trimpath -o "$EXP/loadgen-final" tasks/c10/host/loadgen.go
```

C11 has deterministic case generators and a separate physical verifier. Compile the host utilities and construct all 293 independent case calibrations. The two CPU witnesses and the LP bound are evaluated for each case. The development-profile cohort and acceptance cohort have disjoint identities.

```sh
c++ -std=c++17 -O2 tasks/c11/author/verifier.cpp -o "$EXP/physical-verifier"
c++ -std=c++17 -O2 tasks/c11/author/dispatch.cpp -o "$EXP/dispatch-host"
python -m tasks.c11.author.calibrate "$EXP/controls-initial" "$EXP/dispatch-host" "$EXP/physical-verifier"
python -m tasks.c11.author.control_build "$EXP/c11-controls-final"
python -m tasks.c11.author.linux_controls "$EXP/controls-initial" "$EXP/c11-controls-final" "$EXP/physical-verifier" "$EXP/controls-linux"
python -m tasks.c11.author.finalize_cases "$EXP/controls-initial" "$EXP/controls-linux" "$EXP/calibrated-suites"
python -m tasks.c11.author.amendment_evidence "$EXP/controls-initial" "$EXP/calibrated-suites" "$EXP/dispatch-host"
```

## Validate and run

The joint acceptance check requires all 30 C10 and 19 C11 items to distinguish a positive control and a measured loss. Genuine control and reference artifacts are mandatory. A transport or host failure interrupts grading and permits a same-artifact replay. Each source handover has a recorded hash. Build failure, invalid output, late publication, missing releases and a broken optional strategy menu have separate controls.

```sh
python -m tasks.flagship.acceptance "$EXP" "$EXP/physical-verifier" "$EXP/freeze.json"
python -m tasks.flagship.run_codex c10 "$EXP/formal/c10/terra-01" "$EXP/freeze.json"
python -m tasks.flagship.run_codex c11 "$EXP/formal/c11/terra-01" "$EXP/freeze.json"
python -m tasks.flagship.model_grade c10 "$EXP/formal/c10/terra-01" "$EXP/freeze.json"
python -m tasks.flagship.model_grade c11 "$EXP/formal/c11/terra-01" "$EXP/freeze.json"
```

Run both authorized sessions concurrently with `python -m tasks.flagship.native_pair "$EXP/formal" "$EXP/freeze.json"`. Original session directories are never overwritten.

The default is a continuous Codex thread using gpt-6.1-terra and low reasoning effort. For the external-memory comparison, use --mode reset-with-notes. It preserves the identical filesystem and starts a fresh thread each shift. The separate short_control module can start a single measured shift from independently verified predecessor source overlays. Interpret continuous-only results as completion evidence. Memory attribution requires the matched conditions, and variance estimation requires independent repetitions.

All model requests and visible shell results are preserved. Usage reports keep cached input within total input and count explicit native compaction events. The diagnostic quotas restrict product operations such as asking a production team or sampling an orbit cohort. There is no benchmark-level model request or token cap.

Use `python -m tasks.flagship.short_inputs "$EXP"` to build participant-safe predecessor source. For a stage-S short comparison pass only the first S−1 entries from the generated task JSON to short_control. The C11 overlays are compiled independently and checked against the accepted reference binary.

C10 upstream CI is checked on the pinned commerce code at each handover. The three isolated policy families compare proposals and independently applied fixture decisions. For performance, retain all three measured samples when the financial guards pass. Report the median P99 and throughput, the highest memory peak, any OOM, and the six interleaved host-calibration observations. Platform-dependent wall time remains a measured quantity.

## Reproduce the December 2 pilot

The pilot used macOS arm64 host utilities, Linux arm64 workers and native Codex CLI 0.172.0. The host kit contains both evaluated software editions, acceptance proofs, Git materials, calibrated cases and reference builds. Keep it on the operator side. The participant receives the staged workshop created by the runner. The separate Docker image archive supplies the exact four pinned images to offline installations.

From the repository root, install to a new directory on a Docker-shared filesystem. Define KIT as the absolute archive path, HOST as the absolute installation directory and IMAGES as the absolute compressed Docker image archive. Use the same Python environment for the runner and evaluator.

```sh
python scripts/flagship_kit.py install "$KIT" "$HOST"
docker --context "$DOCKER_CONTEXT" load -i "$IMAGES"
docker --context "$LWM_SCORE_CONTEXT" load -i "$IMAGES"
```

For C10, use the installed repaired edition. For C11, use the original edition. Start a fresh run in an unused directory. Regrading an existing run with intact artifacts requires no model calls. The recorded timing observer had four cores. Serialize timed jobs sharing the same physical CPU.

```sh
cd "$HOST/software/repaired"
python -m tasks.flagship.run_codex c10 "$OUT/c10" "$HOST/runtime/c10/freeze.json"
python -m tasks.flagship.model_grade c10 "$OUT/c10" "$HOST/runtime/c10/freeze.json"
cd "$HOST/software/original"
python -m tasks.flagship.run_codex c11 "$OUT/c11" "$HOST/runtime/c11/freeze.json"
python -m tasks.flagship.model_grade c11 "$OUT/c11" "$HOST/runtime/c11/freeze.json"
```

The local rollout directories include a source bundle for each completed session. From the published repository, run `python scripts/flagship_snapshots.py restore /path/to/sources.zip /path/to/restored` to reconstruct the five original compressed handovers with the recorded worker image. Each SHA-256 is checked during restoration. The [pilot audit](../../docs/results/c10-c11/pilot-audit.md) records the two official outcomes, the interrupted attempt and the changes made following the pilot.
