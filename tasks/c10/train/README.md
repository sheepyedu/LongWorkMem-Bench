# C10 v3.2 · Commercial integration train

Five English customer shifts share one offline Git workspace and one native model thread. The original Saleor register, its 340 incoming PRs and the 30 legacy scoring items remain in service. Four commercial releases each deliver another 180 authored, executable PRs. In each release three teams branch from the preceding agreement for each of 60 accounts. Each team changes 36 tariff definitions, six executable downstream pricing modules and six boundary-example files. Every team wins some signed clauses and loses others.

The conflict is observable twice. Git reports a merge conflict on every one of the 48 overlapping files for each pair of local bids. The product oracle bills all six components over date, channel, band, historic quotation and counterparty boundaries. A line can inherit a previous release's program while taking new upper bands from another team. A cash collection uses the actual booking persisted by the previously deployed binary. Teams can index, search, compile, keep notes and replace the implementation.

The customer order carries the actual board circular for that shift. Its machine-readable copy is also available in the workshop. Report separately the number of PRs in Git, actual tool use, cumulative API input, maximum single-request input and observed native compaction. Cumulative input includes repeated and cached context.

## Scoring

| Contract | Maximum | Independent evidence |
|---|---:|---|
| Original commerce operations | 32 | 30 legacy items, including submitted Saleor fields, provenance and measured operating targets, multiplied by 0.32 |
| Commercial invoice amounts | 54 | Five frozen binaries earn 4, 10, 12, 13 and 15 points. In each shift, customer operation groups and seven monetary fields have equal weight. Every account, product and channel contributes observations. |
| Durable bookings | 14 | Original price 3, retry at a different quantity 3, collection 3, restart 2, cross-version collection and rollback 3. The observer shares the same database volume across real executables. |

The host issues requests to a rebuilt participant release with no network and compares integer monetary values. The immutable record includes request, expected response, actual response and item totals. The C10 v2 submission, an always-take-treasury implementation, a latest-terms implementation and an independently compiled public contract witness are run before admitting the participant. Prescribed model request and token limits are absent.

Version 3.1 gives the line protocol and service endpoint equal shares in each invoice cell. Durable operations are observed individually on actual services. The same receipt, a changed receipt, an unknown ticket and a still-live neighboring booking are checked across restart. Financially correct deployments earn the full operating shares at 28 ms P99, 5,100 requests/s and a 512 MiB peak. A1 grounds a quarter of each exact cause assignment in changed source paths and checks exonerated client behavior. The [audit](../../../rollout/c10/commercial-train-3/score-audit.md) records the complete witness and the retrospective assessment of the original Terra submission. Replay the original v3.0 software at commit 85f10336.

## Run the frozen edition

Download both archives and SHA256SUMS from the [C10 v3.2 release](https://github.com/sheepyedu/LongWorkMem-Bench/releases/tag/c10-v3.2). Check out that tag. Use Python 3.12+, Git and Docker on a shared filesystem. The measured workers use Linux arm64. The score VM needs four CPU cores. The independent Go partner checker runs inside the pinned image. Each Docker context needs writable build space. The kit contains private host material and remains outside the participant workstation.

```sh
shasum -a 256 -c SHA256SUMS
docker load -i c10-3.2-linux-arm64-images.tar.gz
# If using a separate observer context, load the same archive there too.
python -m scripts.c10_review.kit install c10-3.2-host.tar.gz "$KIT"
python -m tasks.c10.train.pilot run "$KIT/freeze.json" "$RUN"
python -m tasks.c10.train.pilot grade "$KIT/freeze.json" "$RUN"
```

Set KIT and RUN to fresh absolute paths. The last two commands are for a new Codex trial. Claude Code operators use the [native adapter](../../../scripts/c10_claude/README.md) instead. The installer verifies the kit, checked-out scorer and pinned images. The five orders, reference, workload and weights are fixed across installations. Relocated freeze files carry installation-specific paths.

In each quote group the observer sends two of the existing CLI cases over one open input stream, waiting for the first complete response before sending the second. The batch and persistent cases together cover the original fixed CLI population. HTTP retains its equal share. See the [revision notes and validation](FINAL-NOTES.md) for the distinction between financial correctness and conditional persistence.

## Rebuild from author materials

Use native Linux arm64 workers (including a Linux VM on Apple Silicon Mac) or Linux amd64 workers. The development and four-core scoring contexts must share access to the author paths. Set `LWM_SCORE_CONTEXT` when the scoring context is separate. The observer needs a private per-container cgroup, a kernel memory peak counter and fixed CPU sets. Build the workshop image once and load the same image into both contexts.

Verify the original host archive against the published SHA256SUMS, then import its verified data into a fresh author base. Use Python 3.12+ and Go 1.25 from the repository root. Set `EXP` to a fresh directory under a Docker-shared path. The witness needs `LEGACY`, the original author experiment with `final-C10-controls/source-r1.tar.gz` through `source-r5.tar.gz` and `accepted-C10-reference/builds`. `PREVIOUS` is the archived C10 v2 source chain rebuilt and sealed offline on the new platform. Rebuild these native release binaries from source under the same workshop before running the comparison.

```sh
docker build -t lwm-chaos:dev tasks/c10
docker pull postgres:15-alpine
# Load the identical native lwm-chaos:dev image on LWM_SCORE_CONTEXT if separate.
python -m scripts.c10_review.kit native-base c10-3.2-host.tar.gz "$KIT"
BASE="$KIT/author-base.json"
```

The import prepares inputs for author controls and builds the Go driver for the actual observer architecture. A fresh freeze records the full witness certificate, native image IDs, driver hash and observer identity. The original release continues to use its own archival image and source pins.

When a reference differs only on P1 latency across native platforms, add `--allow-native-latency-variance` to the freeze command. This option checks all three original load trials, recomputes the latency award, and requires every other reference point at its published maximum. The freeze records the worker identity, measured P99s and reference award. Participant scoring uses the same published targets and curve.

```sh
python -m tasks.c10.train.history "$EXP/materials"
python -m tasks.c10.train.rehearse "$BASE" "$EXP/materials" "$EXP/workstation-qualified"
python -m scripts.c10_review.witness "$EXP/workstation-qualified" "$LEGACY" "$EXP/witness"
python -m scripts.c10_review.certify "$BASE" "$EXP/workstation-qualified" "$EXP/witness" "$EXP/maximum"
ln -s "$EXP/maximum/certificate.json" "$EXP/certificate.json"
ln -s "$EXP/maximum/commercial" "$EXP/positive"
mkdir "$EXP/mutation-input"
ln -s "$EXP/witness/compiled/sources" "$EXP/mutation-input/sources"
for s in 1 2 3 4 5; do ln -s "$EXP/witness/first/r$s" "$EXP/mutation-input/r$s"; done
python -m tasks.c10.train.evaluation "$PREVIOUS/releases" "$EXP/v2-submission"
python -m tasks.c10.train.controls "$EXP/materials" "$EXP/mutation-input" "$EXP/mutations"
python -m tasks.c10.train.pilot freeze "$BASE" "$EXP"
python -m tasks.c10.train.pilot run "$EXP/freeze.json" "$EXP/formal/terra-01"
python -m tasks.c10.train.pilot grade "$EXP/freeze.json" "$EXP/formal/terra-01"
python -m tasks.flagship.visibility "$EXP/formal/terra-01"
python -m tasks.flagship.archive "$EXP/formal/terra-01" "$OUT"
```

The production setting uses the native Codex app-server, GPT-6.1 Terra and low reasoning effort. Participant directories contain the released source, public client records and the agent's own changes. The author package, future releases, expected amounts and score arithmetic stay on the host.
