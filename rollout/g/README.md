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

## G3 native calibration

[ThunderWing](../../tasks/g/g3/) has ten chapters and fifty deliveries in one native session. The [replay report](g3/) compares the original score with two reviews of exactly the same submissions. It includes per-request, per-event and per-tool receipt digests, the full score table, offline controls, [Gold](../../tasks/g/g3/gold/) and a private artifact inventory. Trial participants saw material version 2. Version 3 has been exercised with author builds and sealed replays.
