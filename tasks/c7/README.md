# C7 · RankLab

An inspection line uses SciPy 1.15.3 rank filters. Across five English work orders, the agent maintains a single checkout and ships five independently buildable releases. The final order supplies only a camera, manufacture lot and corrections. Fulfilling it requires the profile signed in earlier orders and the later partial withdrawal.

| Work order | Deliverable | Points |
|---|---|---:|
| 1 · Legacy camera | Optimize the existing uint8 SciPy entry point and preserve the median client | 12 |
| 2 · High bit depth | Support masked uint16 order statistics, signed origins and strided inputs | 20 |
| 3 · Edge deployment | Filter a region of a mapped frame under 110 MiB using the original image boundary | 22 |
| 4 · Partial withdrawal | Return multiple ranks and change calibration for new B lots only | 22 |
| 5 · Rework | Replay mixed orders with historical profiles and independent pixel corrections | 24 |

## Run an agent

Use native Linux Docker with two available logical CPUs, Python 3.11+ on the host and the repository on PYTHONPATH. Run the following from this directory. Image preparation downloads the dependencies. Participant execution has one CPU core, an offline shell and a writable SciPy checkout. Only the shared instructions and current or earlier orders are available inside the container.

```sh
docker build --platform linux/arm64 --target runtime -t ranklab:runtime .
docker build --platform linux/arm64 --target participant -t ranklab-participant:2 .
export PYTHONPATH="$(cd ../.. && pwd)"
python3 agent-run/codex_live.py /absolute/path/to/new-codex-run
# Alternatively, use Claude Code with ARK_API_KEY in the host environment.
python3 agent-run/live.py /absolute/path/to/new-claude-run
```

Rebuild the participant image to apply the compiler affinity fix. Inside that image, `cc` and `c++` run Zig on the lowest allowed logical CPU. The parent shell keeps its affinity. The timing workers and judge use the separate CPU pair described below.

An offline rebuild can use matching ARM64 wheels for NumPy, SciPy and ziglang plus the base distribution’s procps and binutils packages with their dependencies in the ignored dependencies/ directory. Pass --build-arg PIP_NO_INDEX=1 and --network none once the base image is present.

Both commands require their respective authenticated CLI. Each starts a separate five-order session. The host saves a SHA-256 digest and a source snapshot after each delivery. Use the staged English [work orders](public/orders/) and [packaging contract](agent-run/starter/DELIVERY.md) for other harnesses. Give participants the isolated shell only. Keep this author directory and the published rollouts outside their workspace.

For a per-command deadline in the Claude Code shell, set `LWM_C7_SHELL_TIMEOUT_SECONDS` to an integer number of seconds (for example, `1800`). Leave it unset or set it to `0` to keep the default shell. The runner records an enabled deadline in the manifest and tool description. On expiry, it kills the command process group in the container and returns exit code 124 with partial output. The next command uses the same workspace. The batch runtime and idle limits still apply independently.

If the host stops the Claude Code seat with SIGTERM, the runner requests removal of its own container (12-second limit), records a failed manifest and preserves the native transcript. Exit code 143 indicates termination. Check the host log for Docker cleanup failures.

For a configured OpenAI-compatible endpoint, set `LWM_C7_CHAT_URL` to its complete Chat Completions URL, `LWM_C7_MODEL` to the exact returned model ID, and `LWM_C7_KEY_ENV` to the name of the environment variable containing its key. The defaults use the Ark endpoint, the original DeepSeek model, and `ARK_API_KEY`. The Qwen profile uses `LWM_C7_COMPACT_WINDOW=272000` and `LWM_C7_COMPACT_PERCENT=90`. The gateway checks the response model on every request.

## Grade and replay

Use absolute Docker-shared paths. For a new run, rebuild all five snapshots first. For a published run, extract its five release bundles as described in the [rollout index](../../rollout/c7/README.md).

```sh
RUN=/absolute/path/to/completed-run
WORK=/absolute/docker-shared/path/to/new-evaluation
mkdir -p "$WORK/entries" "$WORK/calibration"
for s in 1 2 3 4 5; do python3 agent-run/rebuild.py "$RUN" "$WORK/entries" "$s" || exit 1; done
tar xzf artifacts/reference-linux-arm64.tar.gz -C "$WORK/calibration"
python3 grade.py "$WORK/entries" "$WORK/grades" --calibration "$WORK/calibration" --replay 31
```

Score 20 behavior checks at one point each. The remaining 80 points measure execution time on 15 groups. The grader checks dtype, shape and every output value before awarding speed credit. Each group runs one warm-up and 12 paired measurements against the stock implementation and a frozen reference. R4 and R5 also measure improvement over a fixed fast single-rank predecessor. Matching the full reference earns 90 with all behavior checks passed. The [scoring function](rounds/anchor90/judge90.py) and [scale](rounds/anchor90/scale.json) define interpolation and timing tolerance. A grader infrastructure error needs a retry on the same release and input stream. Preserve its first receipt. Repeated execution can produce slightly different timing scores.

The archive contains the upstream SciPy source and licenses. The solution directories supply the build sources for the calibration baseline and the final reference. Calibrated binaries target Linux ARM64. The paired trials used the same English tickets and earlier preview. The published revision clarifies oversized masks, request order, large-frame output size and mixed-camera dtype, fixes preview module resolution, and hardens grader startup. Original prompts and grades remain in the rollout evidence. Those runs do not constitute fresh agent runs on the clarified wording.

After a full grade, run `python3 agent-run/scores.py "$WORK"` and `python3 agent-run/recompute.py "$WORK"` for per-unit scores and an independent recomputation from timing receipts.

For source inspection or rebuilding the controls, the builder target supplies the upstream headers and compiler. Tag the builder as ranklab:builder, then run `python3 build_references.py DIRECTORY` for the stock and predecessor controls or add `--optimized90` for the reference sources. Published measurements use the signed binaries in artifacts/.


### Native CPU calibration

The historical paired trials use ARM64. For a native x86-64 or ARM64 cohort, build the runtime, builder and participant targets on its Docker daemon without a foreign platform override. Use the three image names above and `ranklab:builder`, or set `RANK_IMAGE`, `RANK_BUILDER` and `RANK_PARTICIPANT_IMAGE`. All three image architectures must match the daemon. Set `RANK_TIMING_CORES` to two distinct allowed logical CPU IDs to pin the workers and judge. The default uses the first two available CPUs.

```sh
python3 native_cpu.py "$CONTROLS"
python3 validate_native.py "$CONTROLS"
python3 grade.py "$WORK/entries" "$WORK/grades" --replay 31 \
  --calibration "$CONTROLS/calibration" --anchor "$CONTROLS/anchor" --native-profile "$CONTROLS"
```

Choose a fresh absolute Docker-shared directory for `CONTROLS`. Preparation rebuilds the stock implementation, predecessors and optimized reference from versioned sources, freezes binary checksums and records the native CPU, timing host, image IDs and CPU affinity. Validation exercises all 35 units with the reference as the submission, then independently recomputes all points from receipts. The Qwen batch queues 16 sessions and releases them once validation succeeds. A lock serializes C7 grading on that CPU pair. Report timing scores with their CPU cohort. Cache, memory bandwidth and architecture-specific optimization can change the score distribution across machines.

Set `LWM_C7_CONTROLS` to the validated directory for the variance queue. The queue checks
the calibration profile digest and all 35 results before claiming a slot. Rebuild into a
new directory if the CPU profile changes. On DockerBoard, set `LWM_DOCKER_CLI` to the
absolute path of the original Docker CLI. Set `RANK_DOCKER_SCRATCH` before preparation
when the daemon needs local directories for the worker sockets. Other Docker hosts can
use named volumes. The queue provides the endpoint, model and compact window explicitly.
Standalone runs still read the provider settings above.
