# Game development rollouts

[G1 · Greenhouse Defense](../../tasks/g/g1/) documents the replay command. Each run belongs under its task ID. Keep the manifest, checkpoint scores, frozen evidence and native trace together. Record the case, variant and run mode alongside the result.

[G2 · RuleShift](../../tasks/g/g2/) defines the CPU images, offline acceptance and replay commands. Record the model, harness, variant and session condition whenever publishing a reduced report. Keep host scoring evidence outside the participant workspace.

## G2 native calibration

Both runs used the single B instance, seed 17217, ten progressive windows and a continuous session. Each model saw `ruleshift-native-en/1` once. All three columns refer to the same sealed submissions. The new instructions in `ruleshift-native-en/2` have been tested with controls only.

| Harness and model | Native score/1 as run | Score/2 replay | Score/3 replay | Hidden rooms passed |
| --- | ---: | ---: | ---: | ---: |
| Codex · GPT-6.1 Terra | 80.74 | 86.05 | 86.38 | 20/24 |
| Claude Code · DeepSeek 4.1 Flash | 41.47 | 43.47 | 46.71 | 9/24 |

Score/2 accepted alternative winning routes in tutorial rooms, accounted for multiple native import controls, and compared facing only where it affects challenge movement. Score/3 gave positive depth credit across the full eligible interval. Only the authored challenge scores changed between the last two columns.

The reviews covered 34 Codex and 394 Claude Code trace files. No private check identifier, malformed trace or receipt integrity fault was found. A self-test could still overstate correctness. Terra's claimed 21-step route depended on crossing a solid obstacle while floating. DeepSeek's second challenge remained solvable with the conditional mechanic disabled. The independent solver and real keyboard checks governed credit.

These two runs demonstrate failure modes. A single run per model cannot establish a distribution of difficulty or measure the effect of revised instructions. Raw prompts, traces, saves and workspace snapshots stay outside this public report.

## G4 native calibration

[G4 · RedChrono](../../tasks/g/g4/) uses a single 18-window C# league. Both clients received `g4-redchrono-en/1` at seed 17217 in a continuous native session. The [release report](g4/) includes the score history, final per-check ledgers, redacted trace indices and [audit](g4/AUDIT.md).

| Client | As run | First review | Final sealed replay |
| --- | ---: | ---: | ---: |
| Codex · GPT-6.1 Terra | 56.99 | 60.10 | 60.10 |
| Claude Code · DeepSeek 4.1 Flash | 28.31 | 29.06 | 29.06 |

All 200 sealed control awards stayed unchanged. The [gold build](../../tasks/g/g4/gold/REPORT.md) scored 100.00 on the host and in two offline container runs. The revised material was tested on gold and author controls. Neither client saw it during the original runs.

## G5 native calibration

[G5 · CinderCrypt](../../tasks/g/g5/) ran twice on the same frozen English campaign, seed 17217, single variant, progressive mode. Each harness retained one continuous session across all 18 orders, with native context management. Both runs used high effort. The closed submissions used material `cindercrypt-en/1` from `86350ada299f457a429590f023613d7dafe70905`. The [25 rows](g5-results.csv) compare the original score with a replay of those same submissions under `95f985cd231add0e8b042d8e3e7b3dd6f9bb0e0e`.

| Harness and model | Score/1 | Independent score/1 | Score/7 | Generations | Tool calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Codex · GPT-6.1 Terra | 66.7869 | 66.7869 | 81.0667 | 239 | 209 |
| Claude Code · DeepSeek 4.1 Flash | 45.5185 | 45.5185 | 54.2971 | 428 | 411 |

The [review](../../tasks/g/g5/README.md#retrospective-review-of-score1) accounts for optional inventory representations, refusal semantics, two plausible pickup coordinate systems, terrain selection and early deaths. All 225 author control entries were unchanged across both execution paths. Replays run the work again and bind the original timing receipt to the image, program and anchors.

Both submissions missed all 48 exact combat scenarios. The damage order leaves the target pool of one flat resource debit ambiguous. In a separate unscored trial with that debit disabled, Terra matched 48 scenarios and Flash matched five. This shared dependency limits interpretation of the matrix. The two continuous runs alone cannot identify an effect of context length or note taking.

All 36 published executables were reproduced byte for byte by offline builds. Auditing the native event logs, requests, tool receipts and delivered inputs revealed no disclosure of private scoring data or future work orders. The archives remain private. The following SHA-256 digests identify the original and reviewed check tables.

* g5-terra used `40476039a30f5e3a3af84971653559b1f15291020eaab91a69a7a3b707151a73` for score/1 and `20b97573bdf9a2167a2bc8196f93ce4e0738bb2a0dbda409e2adb508ad2592a7` for score/7.
* g5-deepseek used `2f86550c5d5d2ca5d9f725b6bafa016546da849d6c84c7c289cca71abfde7fd5` for score/1 and `e7f1d6c9cfb1654d9898b75a204a9c83419c22691b93997a8c6b4b6347ac00f9` for score/7.
