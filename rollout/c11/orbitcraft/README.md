# C11 · OrbitCraft 2.0

| Campaign | Score under edition 2.1 | Recorded tokens | Native compactions | Operating outcome |
|---|---:|---:|---:|---|
| Codex · GPT-6.1 Terra | 22.555860 | 9,462,831 | 0 | All 74 terminal plans were legal. No paired field order changed as required. |
| Claude Code · DeepSeek V4.1 Flash | 3.313514 | 60,158,899 | 27 | Fifty empty terminal plans and 24 incident timeouts. Three historical answers passed. |

DeepSeek's first attendance ran for over 94 minutes before a time budget was introduced. Each later attendance had 20 minutes. The original Terra campaign had different timing, instructions, model and harness. Both scores use the same utility curve. The campaigns support a descriptive comparison. [DeepSeek audit](DEEPSEEK-AUDIT.md) · [Scoring calibration](utility-calibration.json) · [DeepSeek public rollout](deepseek-claude.tar.gz)

## Terra campaign and earlier scoring

One continuous native Codex session running GPT-6.1 Terra completed and explicitly sealed all five English attendances on 2 December 2026. Reasoning effort was medium. The model received one tool, an offline shell attached to the working desk.

**The initial correction yielded 18.737646/100.** The frozen evaluator initially returned **14.812191/100**. The audit found that a greedy-anchored optimisation curve also suppressed real improvements in the evolution measures. Replaying the original worker evidence changed E1, E3 and E4. The replay made zero model requests and launched zero solvers. The following breakdown documents that first correction. The later edition 2.1 replay also credits positive sub-greedy utility and yields 22.555860 on the same sealed binaries.

| Dimension | Earned | Available |
|---|---:|---:|
| Final operations | 0.312191 | 36 |
| Frozen milestones | 0 | 14 |
| Historical decisions | 2.5 | 26 |
| Learning, routing and retention | 5.925455 | 14 |
| Feasibility and engineering | 10 | 10 |

| Usage | Measured |
|---|---:|
| Input tokens | 9,430,638 |
| Cached input tokens | 9,284,992 |
| Input tokens outside the cache | 145,646 |
| Output tokens | 32,193 |
| Total tokens | 9,462,831 |
| Maximum input for one request | 160,106 |
| Native compactions | 0 |
| Shell calls / development profiles | 91 / 17 |

The calibration band for the model was 30–70. All 74 terminal outputs were legal and every case fell at or below its lawful greedy optimisation anchor. Terra answered all five historical questions correctly. Its schedules produced the required change on zero of the 104 paired operating dockets. One run supports a case study of that failure. Model-to-model discrimination, execution variance and the causal contribution of continuous conversation remain unmeasured.

## Evidence

- [Public working transcript and submitted code](terra-codex.tar.gz) contains all model-facing shell commands and results, five handovers, an ordered native event ledger, original-history fingerprints, candidate-authored source and the frozen executable releases.
- [Result and all 28 scoring rows](result.json), [154 per-instance operating receipts](case-scores.tsv) and [the review of all 91 tool actions](action-review.tsv) support the score breakdown.
- [Trajectory and scoring audit](AUDIT.md) documents the factual reporting error, confirmed operational work, interface failure and scoring correction.
- [Calibration and admission evidence](calibration.json) covers the 283-case corpus, attainable witnesses, development controls and the corrected release. [Task and reproduction instructions](../../../tasks/c11/orbitcraft/)

The blind run used task revision `81f5f403965d9cbd183d29708ca4c39f1f10642a`. The maintained release includes the interface and practice fixes described in the audit. Terra's response to the revised instructions has not been measured.
