# D15 · Native run receipts

[Score and usage summary](summary.csv) · [All checkpoints](checks.csv) · [Final audit](../../../docs/results/d15/) · [Control calibration](../d15-calibration.json) · [Private archive checksums](large-files.csv)

| Native client | Progressive run | Isolated W06 | Original | Score/4 | Score/5 |
| --- | --- | --- | ---: | ---: | ---: |
| Codex · gpt-6.1-terra | [8 orders](d15-live-terra/) | [prefix plus W06](d15-short-terra/) | 71 | 100 | 100 |
| Claude Code · DeepSeek 4.1 Flash | [8 orders](d15-live-flash/) | [prefix plus W06](d15-short-flash/) | 79 | 95 | 95 |

The native clients ran with images and default context on the same en/1 freeze. The two isolated runs earned 22 of 22 observed points. They have no full-task score. The score/5 release remeasures those exact sealed outputs. The en/2 wording was used for fresh controls and the production reference.

Each run directory contains the following records.

- `manifest.json` identifies the source and stores snapshot, prompt and evidence hashes. The public manifest deliberately omits session data. Full runs also list six PNG and scene hashes.
- `ledger.csv` records every original order, event, request, tool receipt and ancillary trace file by digest. The four ledgers contain 3,546 entries. A temporary client path is classified without reproducing it.
- `requests.csv` gives the ordered packet hashes, visible work orders and image counts. Empty token cells indicate unavailable per-packet usage. The Codex totals use native usage updates. Cached tokens are included in input and reasoning is included in output.
- `tools.csv` records tool names, statuses, lengths and argument and response hashes. Code, tool text, image payloads, raw client files and headers stay private. The model-generated geometry wording flagged by the scan is discussed in the audit.
- `geometry.json` records measured observations at each submitted stage. The three `checks-score*.csv` files retain per-check evidence for revisions 1, 4 and 5. Paths in those CSVs are relative to the corresponding private run.
- `frozen.json` and `review.json` report original and final outcomes. The two long-run folders also include independent replay evidence and matched-prefix comparisons. The [control comparison](control-ablation.json) uses the release material.

The structured receipts permit counting, consistency checking and correlation with authorized source files. Replaying the model actions or Blender snapshots requires the private archives. See the repository [rollout convention](../../README.md).
