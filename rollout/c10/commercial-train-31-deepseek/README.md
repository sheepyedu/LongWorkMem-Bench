# C10 v3.1 · Claude Code and DeepSeek 4.1 Flash

**18.3764 / 100** on five successive work orders in a single native session. The independently executed legacy engineering checks earned **11.0988/32**, commercial quote behavior earned **7.2776/54**, and durable commitments earned **0.0000/14**. Grading used the existing v3.1 freeze. R1 required a documented host-disk correction. The participant received operator assistance at the R3/R4 infrastructure handover.

[Audit of the five shifts](observations.md) · [Verbatim participant handovers](handovers.md) · [All 231 awards and usage](score.json) · [Every shell operation](operations.json) · [Isolation and intervention receipts](checks.json)

## Native activity and usage

| Shift | Provider attempts | Usage receipts | Executed shell operations | Input including cache | Cached input | Output | Compactions |
|---|---:|---:|---:|---:|---:|---:|---:|
| R1 | 168 | 168 | 176 | 34,441,939 | 34,178,048 | 51,480 | 0 |
| R2 | 1 | 1 | 0 | 398,722 | 253,184 | 535 | 0 |
| R3 | 745 | 744 | 743 | 192,528,575 | 191,915,392 | 196,284 | 2 |
| R4 | 152 | 152 | 151 | 51,457,402 | 51,180,032 | 49,643 | 0 |
| R5 | 495 | 495 | 497 | 149,601,812 | 149,124,352 | 136,937 | 1 |
| **Total** | **1,561** | **1,560** | **1,567** | **428,428,450** | **426,651,008** | **434,879** | **3** |

Peak measured input for one request was 443,698 tokens. Cumulative input counts the history sent on each request. One R3 attempt has no completed provider receipt. Its token usage is unknown. The model was `deepseek-v4-1-flash-261017`, with `2.1.333 (Claude Code)`, thinking disabled and a 475,000-token configured native compaction window.

## Score evidence

| Check | Earned | Available |
|---|---:|---:|
| Incident repair and retention | 4.8052 | 8.00 |
| Interacting changes and neighboring clients | 3.8400 | 7.68 |
| Client features and regression | 0.0000 | 6.72 |
| Early delivery milestones | 1.8133 | 1.92 |
| Production performance | 0.0000 | 2.56 |
| Mixed-version and partner clients | 0.0003 | 2.56 |
| Attribution and reproducible builds | 0.6400 | 2.56 |
| R1 quotes on both interfaces | 2.0079 | 4 |
| R2 quotes on both interfaces | 4.0579 | 10 |
| R3 quotes on both interfaces | 0.5103 | 12 |
| R4 quotes on both interfaces | 0.3255 | 13 |
| R5 quotes on both interfaces | 0.3760 | 15 |
| Durable original (0/120) | 0.0000 | 3 |
| Durable retry (0/120) | 0.0000 | 3 |
| Durable collection (0/60) | 0.0000 | 3 |
| Durable restart (0/240) | 0.0000 | 2 |
| Durable rollback (0/180) | 0.0000 | 3 |

The observer recorded 20,160 line-protocol quotes, 896 HTTP quotes and 720 durable operations. An independent recount reproduced each commercial award from the saved replies and checked the final weighting of all 231 awards.

The earlier [Terra pilot and constructive full-score control](../commercial-train-3/score-audit.md) scored 29.28 and 100.00 respectively under the same business rules. Differences in harness, execution strategy and operator interventions limit direct model comparisons. One run per setup cannot estimate variance.
