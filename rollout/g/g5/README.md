# G5 · CinderCrypt results

Two native clients completed the [same original campaign](../../../tasks/g/g5/) over 18 consecutive orders. They used the native context policy, high effort, seed 17217 and one session each. The final review replayed the original submissions offline. It made no new model calls.

| Client | Frozen | Frozen replay | First published review | Final review | L1 / 14 | L2 / 75 | L3 / 11 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex CLI 0.177.3 · GPT-6.1 Terra | 66.7869 | 66.7869 | 81.0667 | **81.0667** | 14.0000 | 56.0667 | 11.0000 |
| Claude Code 2.1.337 · DeepSeek 4.1 Flash | 45.5185 | 45.5185 | 54.2971 | **51.2971** | 13.0306 | 33.1898 | 5.0767 |
| [Gold author solution](../../../tasks/g/g5/gold/report/final/) | | | 100.0000 | **100.0000** | 14.0000 | 75.0000 | 11.0000 |

Both participant runs used `cindercrypt-en/1`. The frozen judge was [score/1](../../../tasks/g/g5/README.md#retrospective-review-of-score1) at `86350ada299f457a429590f023613d7dafe70905`. The earlier review used score/7 at `95f985cd231add0e8b042d8e3e7b3dd6f9bb0e0e`. The final executable, scoring code and prospective material revision are at `d49d8e00c1fce5c69e4d77df49c4a3bf6417c175`. Score/8 keeps the original row weights, thresholds, workload, seeds and gate factors. It checks the actual inventory and loot from the versioned replay before importing a save. That exposed one three-point loss for Flash. [Audit findings](AUDIT.md) explain this difference and the shared ambiguity behind two zero scores on the combat matrix. Future participants get `cindercrypt-en/2`. The two old runs do not measure performance on those clarifications.

## Sessions

| Client | Elapsed | Requests | Generations | Tools | Input | Cached input | Output | Reasoning in output | Compactions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Terra | 1 h 40 m 27 s | 240 | 239 | 209 | 53,925,224 | 53,742,336 | 263,460 | 131,341 | 0 |
| Flash | 1 h 17 m 51 s | 428 | 428 | 411 | 174,329,772 | 173,535,744 | 694,331 | 318,008 | 0 |

Terra includes a non-generating warmup. The 428 upstream Messages translations for Flash describe the same decisions. Token counters include repeated history. The largest observed single inputs were 426,770 and 767,579 tokens. The clients reported no compaction events. The participants could keep notes. Two continuous sessions alone cannot identify the effect of context size or external notes on skill.

## Controls

Each historical binary was replayed against the new judge with its original externally measured timing receipt. All 225 individual awards matched across score/1, score/7 and score/8. Independent fresh builds were also graded in a container, replayed on the trusted host, then graded again offline. Those three paths agreed exactly on every row for each new build. Only the performance row varies between old and fresh measurements.

| Author control | Sealed award on all three judges | Fresh build | Fresh performance / 10 |
| --- | ---: | ---: | ---: |
| reference | 98.4577 | 98.4596 | 8.4596 |
| blank | 0 | 0 | 0 |
| wrong_order | 86.7149 | 86.3706 | 8.4773 |
| scaled_burst | 93.4490 | 93.4479 | 8.4933 |
| unpatched | 68.3356 | 68.3864 | 8.4887 |
| naive | 90.0000 | 90.5410 | 0.5410 |
| legacy_loss | 95.3874 | 95.2509 | 8.4176 |
| resurrection | 75.6152 | 75.4033 | 8.4462 |
| drift | 90.0000 | 90.0000 | 0 |

The reference control supports deliberate mutations. Gold is a separately compiled playable solution. See [control totals](control-totals.csv) and [all control awards](controls.csv).

## Public evidence

Run `python rollout/g/g5/verify.py` from a clone. It checks the cross-table links, counts, sums, Gold results and PNG checksums using only the Python standard library. It cannot authenticate withheld records from their digests alone.

* [Summary](summary.json), [25 checks](scores.csv) and [36 window ledgers](windows.csv) give all scoring stages, token counters and workload outcomes. The [earlier comparison](../g5-results.csv) remains available for reproducing the score/7 publication.
* [Terra](terra/) and [Flash](deepseek/) each include `records.csv`, `requests.csv`, `tools.csv`, `history.csv` and `seals.csv`. The 9,292 record rows use one-based source lines, file-level rows use line 1 and auxiliary records use window 0. SHA-256 covers each original line including its terminator, or the full file for file-level entries. Event and subtype are transport labels. The request digest covers the recorded native request envelope. Flash also includes its paired upstream exchange digest.
* Tool digests cover compact sorted-key UTF-8 JSON. A tool row links to the native request that carried the receipt. [Ten Terra presentation changes](terra/transformations.csv) are recorded separately. For history, `epoch` identifies the captured release and `window` identifies the binary used to replay it. The `items` and `loot` fields describe the save import. `final_pass` is the complete score/8 decision at W17. W18 history is diagnostic.
* All participant code, raw prompts, generated text, bodies, images, native identifiers and authentication data stay outside this publication. The [storage register](ARTIFACTS.md) closes the report with the full [absolute paths, byte sizes and SHA-256 values](artifacts.csv).
