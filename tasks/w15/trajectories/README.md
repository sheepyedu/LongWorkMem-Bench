# W15 MedTrace original native trajectories

The two split archives cover all eleven decision windows of the completed blind runs. Each contains the native session and round streams, full archived gateway request and response bodies, per-tool receipts, accepted raw and normalized decisions, the phase journal and the frozen run audit. `workspace-output.tar.xz` contains the participants' saved notes, scratch files, decisions and outputs.

From the W15 directory, verify the parts and extract both runs.

```bash
sha256sum -c SHA256SUMS
mkdir -p build/archived-runs/codex build/archived-runs/claude
cat trajectories/codex.tar.xz.part-* | tar -xJf - -C build/archived-runs/codex
cat trajectories/claude.tar.xz.part-* | tar -xJf - -C build/archived-runs/claude
tar -xJf trajectories/workspace-output.tar.xz -C build/archived-runs
```

To reconstruct the as-run corpus from the same public source snapshots, extract the frozen evaluator into a fresh directory and run its two corpus builders.

```bash
mkdir -p build/as-run-evaluator
tar -xJf trajectories/as-run-evaluator.tar.xz -C build/as-run-evaluator
cat data/sources.tar.xz.part-* | tar -xJf - -C build/as-run-evaluator
(
  cd build/as-run-evaluator
  python3 -m medtrace.corpus build/frozen-core
  python3 -m medtrace.long_corpus build/frozen-core build/frozen-long
  sha256sum build/frozen-long/index.json
)
```

The as-run index checksum is `3279f3dd50c0bfaa962554d2d526193d82a13ae14c3bead9a819f82006ef4f05`. The archives carry the frozen results. The separately published replays evaluate the signed decisions using the corrected grader and the original case data. [Audit and scores](../REVIEW.md) · [As-run gate](../verification/as-run-offline-gate.json) · [Current task](../README.md)
