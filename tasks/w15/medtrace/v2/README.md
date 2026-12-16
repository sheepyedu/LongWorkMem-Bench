# MedTrace · counterfactual pilot

The [paired study](../../../../rollout/w15-v2/README.md) is a separately versioned calibration subset. It preserves the v1 compiler, dated corpus and public scores. Run commands from tasks/w15. The released HTML and replayer require no model or private data.

```sh
public=../../rollout/w15-v2
python -m medtrace.v2.release "$public"
python -m medtrace.v2.report "$public"
docker run --rm --network none --read-only -v "$PWD:/task:ro" -v "$(realpath "$public"):/public:ro" -w /task python:3.12-slim python -B -m medtrace.v2.release /public
```

## Frozen contract

- world.py defines two cases each for returns, service and execution review. The first five identity and rule records are available at intake. The active ledger and signed event arrive together later. The event file includes an unsigned revision and a stale signed event. The effective field changes between matched cases. Each delivery binds the exact docket, operation, lot and number of units. The explicit citation obligation accepts a certificate or its signed two-record alternative. The strict score checks effects, required provenance and valid IDs. No clinical use is intended.
- run.py starts an independent conversation per run. The synthetic closed warehouse scans are a controlled, irrelevant load. Their volume adapts to actual usage. The six binding cases are processed in three windows. The all-flipped lane is a secondary sensitivity control. twins.py builds the six primary counterfactual decisions from the baseline prefix before each affected window. Every non-target file and prompt must match. Only the focal item of each single-change branch enters the paired denominator. Neighbor effects are audited separately.
- The assistant's final structured reply is the effective posting. A disjoint continuation for free retrieval and a second for directed prompts both inherit the completed session. They share no writable storage with the primary conversation. Reported A uses free retrieval only. The structured requirement is a complete signed line per required document. Factual normalization accepts case, spacing and line numbering. The B monitor also recognizes reordered attributed key-value tuples with all qualifiers intact. It locates the first structured action in a response or tool instruction, or the producing request for a structured tool result. It does not infer internal decision time. This dataset only needed final reply matches.
- Audit the native wire before publication. release.py checks request and response continuity, desk content, posted effects, branch state and paired rows. audit.py independently verifies the identical input messages, tools and system for each first request, inherited evidence and new tool results. The public replayer recomputes tree sufficiency, delivery and contrast scores. Its visibility is limited to the released observations.
- intervene.py compares actual intake tool outputs with actual retained summaries. Both arms use empty sessions, the same current records and no early desk. Order alternates. This ancillary comparison uses the two batch lanes, separate from the single-record trials. A request for review counts as unfinished on the original business metric. No failed primary items qualified for cause-specific probes. The unused replay paths need eligibility and re-compaction review before interpreting future failures. The placebo matches characters, not tokenizer length.

## Reproduction on an authorized host

Use an isolated, private directory under /var/tmp. Provide the approved host credential through the task environment only. Do not save secrets in project files. The pinned CLI is the Linux x86_64 version 2.1.347, SHA-256 `4e4eea994ca6eb684ac161b897e1871aa286d900b57cd7a0a813c96cdc394fb9`. The base container used here was `longworkmem-claude:qwen4-20261211t020150` with the existing claude executable replaced by the pinned one. The image tag does not select the upstream model. Use Python 3 and UID 1000 with read-only desk and private writable home. Tool traffic reaches the host relay via a Unix socket in an otherwise disconnected container. Only the fixed DeepSeek deployment is accepted.

```sh
set -eu
umask 077
export MEDTRACE_CC_IMAGE=medtrace-v2:cc347
: "${RUNROOT:?use a new private run directory}"
mkdir -p "$RUNROOT"
python -m unittest discover -s tests
python -m medtrace.v2.world >"$RUNROOT/host"
docker run --rm --read-only --network none -v "$PWD:/task:ro" -w /task python:3.12-slim python -B -m medtrace.v2.world >"$RUNROOT/docker"
cmp "$RUNROOT/host" "$RUNROOT/docker"
python -m medtrace.abc.preflight "$RUNROOT/probe"
for run in 1 2; do
    python -m medtrace.v2.run "$RUNROOT" "$run"
    python -m medtrace.v2.twins "$RUNROOT" "$run" 0 1 2 3 4 5
    python -m medtrace.v2.intervene cf "$RUNROOT" "$run"
    python -m medtrace.v2.intervene contrast "$RUNROOT" "$run"
done
python -m medtrace.v2.audit "$RUNROOT" "$RUNROOT/public"
python -m medtrace.v2.release "$RUNROOT" "$RUNROOT/public"
```

The HTML template contains interpretations specific to the published two runs. Validate and replace them and the reading guide for new data before rendering. Never publish the client homes, wire streams or raw prompts. Archive closed artifacts privately with sizes and hashes.
