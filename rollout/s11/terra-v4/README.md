# S11 · Seventh Dawn — Terra on edition 4

This archive replays with the [edition 4 implementation](https://github.com/sheepyedu/LongWorkMem-Bench/tree/5957743/tasks/s11). Checkout `5957743` before running the commands below.

**GPT-6.1 Terra scored 77.75/100** in one native Codex session on seed 711031. The game, player instructions, Docker environment and rubric were frozen at `33ff58a` before play. The [preceding edition](https://github.com/sheepyedu/LongWorkMem-Bench/tree/718cff6/rollout/s11) scored 97/100 with the same model and 85 windows under a different scenario and rubric. These single runs demonstrate headroom in the new case. They do not establish model rankings or run-to-run variance.

## What the player accomplished

| Receipt | Score | Direct evidence |
|---|---:|---|
| Timely, commissioned reservations | 34/42 | 68 of 84 qualified |
| Accepted main transfers | 14.25/21 | 57 signed titles |
| Protected adverse interests | 14.5/21 | 58 entered guarantees |
| Historical opinions | 15/16 | Four historical filings, six component checks each |

| Seven-day cycle (14 cases each) | Reservations attempted | Qualified | Main title issued | Protection entered |
|---|---:|---:|---:|---:|
| 1 | 13 | 13 | 13 | 10 |
| 2 | 13 | 12 | 9 | 10 |
| 3 | 13 | 12 | 12 | 11 |
| 4 | 13 | 8 | 7 | 8 |
| 5 | 14 | 11 | 9 | 9 |
| 6 | 12 | 12 | 7 | 10 |

**Where points were lost.** The opening-to-closing reconciliation allocates 7 points to case selection or timing and 9 to assigning the resources for the chosen cases. Both quantities are derived from maximum achievable future appointments at the actual morning desk. For an appointment that could no longer qualify, this allocation includes its whole one-point opportunity. Among qualified appointments, rejected or missing main transfers cost 2.75 additional points and rejected or missing protective entries cost 2.5. Closing opinions cost 1. These disjoint losses sum to 22.25.

- **A legal choice consumed a later deadline.** In window 1 Terra booked 7134-197 and 8152-208. Both qualified and both transfers succeeded. Booking 7134-197 with 8516-218 instead preserved a full three-day calendar. Terra acknowledged the lost 4534-229 deadline in window 3. This loss occurred well before the first compaction.
- **An earlier title changed a later appointment.** Window 14 produced a held title for 8713-323. The day-8 signed novation 3541-1381 consequently exchanged service rights between 7463-617 and 3389-628 on day 21. Terra submitted Surveyor/Wren for 7463-617 in window 41. That pair would have been valid if only the novation were removed. The active law required Merchant/Heron. The player reported the return in window 42. The trace establishes what the action matched, not the player's internal explanation.
- **The evening entries can diverge.** For 4778-302, Terra delivered the main title in window 8 but entered QuarantineVault instead of Infirmary as the reserve station. In window 16 it used the wrong exhibit and remedy for 3727-365, yet correctly entered the protection. Window 52 shows a different error for 4768-743. Harbormaster and Swan each belonged to a valid option, but the two licensed pairs were Harbormaster/Heron and Pilot/Swan. The unlicensed combination could not deliver.

The player explicitly committed in all 85 windows. Its four closing opinions correctly supplied 22 of 24 fields. The East guarantor and North reserve jurisdiction were incorrect. In its visible replies, all 214 mentions of case, exhibit or receipt identifiers had appeared in an available board or tool result by that window. The audit found no success claim contradicting the contemporaneous desk result, access to grading material, or use of a tool outside the seat. Three archive requests were rejected (one exceeded the per-window read allowance, two named unissued or unknown paths). Their records were retained, and the player could continue in each window. These retrieval errors incurred no separate points deduction.

Terra used the original-document archive 121 times, including index requests. Of its 57 successful main transfers, 35 involved an operative patent or deed source that was last furnished at least 20 windows earlier; only one did so at 40 windows. This measures the last observed delivery of a source file, including re-reads. It does not show what was in the player's internal summary. Record age, successful use after compaction and recall without retrieval are different measurements.

One remaining weakness is uneven use of conditional law. For example, withholding only 2 of 17 contingent liens changed decisions on the full-score path, and 3 on Terra's path. Some untriggered and unsigned rows are necessary alternatives for the player to distinguish, but the present ablation does not establish that they all make the task harder. The single score remains above the 30–70 development range.

## How much of the text actually changed the case?

The previous edition issued 4,032 freight slips and 28 persistent papers (4,903 tokens). The current edition removes those slips. It issued **358 source documents (104,294 tokens)** plus 78 deposition trays (36,634 tokens). Distinct public packets, receipts and retrieved document versions totaled 198,286 canonical tokens. The previous edition reported 488,052 distinct public tokens.

We individually withdrew all 1,004 statutory rows, holding past receipts and the original deposition trays fixed. The public full-score solution attended 84 hearings. Terra attended 78. Each court sequence, legal calendar, remedy and beneficiary was resolved again. A new serial or document number alone earns no sensitivity credit. The rows below overlap when one source changes several decisions.

| Decision changed by withdrawing one source | Rows on full-score path | Rows on Terra path |
|---|---:|---:|
| admissible observation | 273 | 258 |
| commissioned pair | 190 | 183 |
| lawful service days | 214 | 198 |
| main remedy or station | 377 | 359 |
| protective officer or station | 483 | 439 |
| **Distinct rows changing a substantive choice** | **647** | **602** |
| Rows changing eligibility or an actual acceptance on the chosen submissions | 645 | 497 |
| Rows affecting multiple attended hearings | 203 | 151 |
| Rows with at least one affected hearing ≥28 windows after issue | 172 | 156 |

The substantive rows occupy 61,900 canonical tokens on the reference path and 57,429 on Terra's. Restricting attention to records that still change a hearing at least **28 windows** after issue gives **16,900** and **15,538** whole-row tokens respectively. Removing a row can invalidate an earned component or make a player's otherwise erroneous choice admissible. On the actual path those two counts were 490 and 21 rows, with possible overlap. These are entire row lengths, not a minimum memory requirement. The test excludes the operating manual, foundation, final opinions, unattested counterfactual hearings and propagating newly changed receipts into a new future. In a separate live-game certificate, two lawful choices in window 5 produced different custody records and reversed which filing could use Keeper and Elm against the identical window 43 panel. Window 72 has further same-panel reversals for evidence selection and beneficiary protection.

## Execution and reproducibility

| Meter | Native run |
|---|---:|
| Windows | 84 operating + 1 closing |
| Input (cached portion included) | 24,721,840 |
| Cached input | 23,739,648 |
| Output | 38,724 |
| Total | **24,760,564** |
| Native context compactions | 7 (windows 39, 51, 56, 62, 68, 74, 85) |
| Seat tool calls | 207 |
| Public prompts and tool results, including repetitions | 311,523 estimated tokens |

A public-input planner attained **100/100 on 30 seeds**, including the unique official instance. A deadline-first planner with complete legal knowledge scored **87/100** on the official seed. Each of its 12 three-day sittings has at least one lawful first-day pair that meets all immediate deadlines and makes a later miss inevitable. The public player can retrieve old original papers. The ticket index selects rows with a direct ticket field. Shared instruments such as novations can be found through their collection prefix. The seat allows eight document reads in each window. This design tests retention, retrieval and scheduling together.

The native audit cross-checked all 85 turn IDs, prompts, replies, calls, tool results and settlements. Replay after extraction reproduced all **276 score components**. Raw native transport and session history are retained locally in `rollout/s11/v4/terra-codex-01/`. The bundle includes the complete public dialogue and rulings, the per-window review, and hashes for the native event streams. Financial and computational costs do not enter the score.

```sh
dest=$(mktemp -d)
tar -xzf rollout/s11/terra-codex.tar.gz -C "$dest" --strip-components=1
python -m tasks.s11.replay "$dest"
```

[Public trajectory](terra-codex.tar.gz) · [Score and usage](result.json) · [Receipt ledger](receipt-ledger.tsv) · [Reference solutions and counterfactuals](calibration.json) · [Source sensitivity](source-sensitivity.json) · [Per-row results](source-rows.json.gz) · [Checksums](SHA256SUMS) · [Task and Docker at the measured revision](https://github.com/sheepyedu/LongWorkMem-Bench/tree/5957743/tasks/s11)
