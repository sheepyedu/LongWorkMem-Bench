# W2 framework · Score calibration 2.2

The original tender and the framework trial both recorded FORM on all four old-form opening rows, despite almost all substantive rulings being correct. The framework trial also calculated the discounted package correctly, yet filed eight gross amounts in its official evaluation. All 56 monetary lines were correct. These observations motivated a redistribution from repeatable lookups to earlier service evidence, posted quantities and the amounts in the signed evaluation. [Eight-shift audit](framework.md)

| Responsibility | Maximum | Reviewed 2.1 | Development replay 2.2 | Explanation |
|---|---:|---:|---:|---|
| Disclosure | 20 | 20 | 20 | All five newly checked first dispatches arrived at the appointed transport route in shift 3. |
| Opening | 24 | 23.25 | 20 | Four erroneous historical bases now cost 4 points combined. The decisions and tickets continue to earn separate credit. |
| Recovery | 18 | 18 | 18 | Both service recoveries, the historical rulings and sequential transfers matched. |
| Evaluation | 24 | 20.8889 | 17.6667 | Eight gross amounts filed instead of net cost now lose 6.3333 points combined. |
| Handover | 14 | 9.4286 | 9.5 | The actual workbook passes all 12 new assertions. No awards or private notices were recorded. The historical portal rejected a valid legal name. This part of the loss remains confounded by that interface defect. |
| **Total** | **100** | **91.5675** | **85.1667** | Original live score 83.3003 under scorer 2, before the documented alias and receipt repairs. |

Both old bundles verify unchanged under their archived reviewed contracts. The original tender replays at 95.9667 and had no framework credits. Only the framework trajectory supports a full 2.2 rescore. For the 496 shared checks the pass/fail vector is identical in 2.1 and 2.2. All 17 new assertions passed on this trajectory. The fall of 6.4008 points comes entirely from the revised weights. No request to a model was made. The two runs were inspected during design, so this is retrospective calibration. It cannot establish new-model separation or within-model variance. [All 513 checks and changes in points](score-2.2-replay.csv)

| Isolated control on reference evidence | Score 2.1 | Score 2.2 |
|---|---:|---:|
| Correct operator / empty submission | 100 / 0 | 100 / 0 |
| Keep correct paperwork, remove all actual postings, awards and final notices | 39.0738 | 38.6417 |
| Omit the first Harbor dispatch but complete its lawful later recovery | 100 | 99.6 |
| Copy FORM into all old-form bases | 99.25 | 96 |
| File gross instead of net only in the evaluation register | 96.8889 | 93.6667 |
| Correct workbook responses only at the three named quantities | 100 | 98.5 |
| Overstate lot B by one cent at 624 | 100 | 99.9062 |
| Carry the former optimal pair into quantity 1,085 at correct own prices | 100 | 99.8125 |

The units distinguish successful dispatch from carrier acknowledgement, and selecting an optimal package from correctly pricing a selected supplier. The single-cent control loses only 0.09375 points before rounding. Either optimal pair at the 1,084-unit tie earns full selection credit. The three nonexistent accounts mentioned in the framework handover never appeared in a filed transfer, and no narrative style or keyword checks enter the main score. [Full controls](score-2.2-controls.json) · [Weights and timing](../../../tasks/w2/scoring.md)

To reproduce the retrospective score, pass a Docker-shared temporary directory. The command verifies the archive hashes, replays its original reviewed checks, then recalculates the 2.2 checks on the same frozen journals and workbook.

```sh
python -m tasks.w2.evidence rescore rollout/w2/deepseek-v4.1-flash/framework-17217-A /path/on/shared/volume
```
