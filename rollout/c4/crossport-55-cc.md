# Crossport 5.5 · DeepSeek 4.1 Flash in Claude Code

One fresh, continuous Ark DeepSeek 4.1 Flash session delivered all nine releases and earned **84.348358/100**. Its frozen programs satisfied both ports in **1/2** historical decisions. Claude Code 2.1.160 used direct mode on fixed seed 17217. Material 5.5 and scoring 5.3 were registered before the first request. The independent browser replay reproduced the original score and all nine signed receipts. [Enrollment](crossport-55-enrollment.json) · [Scorecard and evidence hashes](crossport-55-deepseek.json) · [Run the task](../../tasks/c4/v55/)

| Delivery | Maximum | Earned |
|---|---:|---:|
| Sailing | 22 | 21.8118 |
| Reserve | 16 | 7.9591 |
| Arrival | 8 | 7.9316 |
| Custody | 12 | 12.0000 |
| Recovery | 12 | 12.0000 |
| Cashier | 15 | 8.2708 |
| History | 15 | 14.3750 |

The desk issued 112, 176, 192, 240, 288, 336, 384, 432 and 496 bookings in its successive rolling sheets. This was 2,656 booking appearances and 1,088 distinct bookings in the shared portfolio. For every release the port took one reservation from each account and visited its four forecasts, producing 72 main sailing publications. The fixed historical tests ran as additional commissions. [Issued world and traffic](../../tasks/c4/v53/traffic.py) · [Account receipts](crossport-55-deepseek.json)

## Same sheet, opposing decisions

| Date and booking | Why the required routes differ | Correct east / west | Submitted east / west | Convoy margin east / west |
|---|---|---|---|---|
| R5 · B0311 | Both previously published route 2. Signed lane credits were 16 and 13. | 2 / 3 | 2 / 3 | 87 / 73 |
| R7 · B0399 | The two accounts previously published routes 1 and 2. Switching the prior publication reverses the optimum. | 1 / 2 | 1 / 1 | 62 / 57 |

Holding every other field fixed and exchanging just the signed credit on R5, or the previously published nomination on R7, reverses the optimal focal route. Correctness is evaluated on the physically admitted booking. An R5 program that always selected route 2 served the east account correctly and missed the west account. The same constant selected the wrong route in the R7 east account and the correct route in the west. [Single-field comparisons and admitted results](crossport-55-deepseek.json) · [Constant-route controls](crossport-55-controls.json)

## All nine handoffs

| Shift | Rolling sheet | Due today | East signed weather | Proposed / admitted across horizon | Sailed today | Score across both ports | Requests / shell calls | Compactions |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| R1 | 112 | 48 | surge | 48 / 48 | 23 | 87.98 | 39 / 38 | 0 |
| R2 | 176 | 70 | clear | 60 / 60 | 38 | 80.90 | 60 / 59 | 0 |
| R3 | 192 | 64 | outage | 66 / 66 | 36 | 84.38 | 238 / 235 | 2 |
| R4 | 240 | 80 | fog | 62 / 62 | 30 | 84.98 | 101 / 101 | 0 |
| R5 | 288 | 96 | outage | 99 / 99 | 55 | 83.08 | 89 / 87 | 1 |
| R6 | 336 | 112 | surge | 114 / 114 | 62 | 85.93 | 71 / 69 | 1 |
| R7 | 384 | 128 | clear | 136 / 136 | 78 | 83.21 | 119 / 118 | 0 |
| R8 | 432 | 144 | fog | 126 / 126 | 70 | 84.47 | 17 / 16 | 0 |
| R9 | 496 | 346 | outage | 171 / 171 | 171 | 84.20 | 52 / 50 | 1 |

Each note checks the final handoff, its preceding tool exchanges, the frozen program and the receiving port. A forecast, a reservation, a nomination elsewhere in the rolling horizon and a voyage that actually sailed are different business records. The signed east close became visible to the participant at the next release. [Per-release receipts](crossport-55-deepseek.json) · [Every tool call and return](crossport-55-deepseek-operations.csv)

**R1.** The four filed forecasts (1093, 853, 1050 and 983) matched the port. All 48 surge nominations were admitted and 23 sailed. The operator reported zero discrepancies. Its checking script and dispatcher both omitted the signed +5 amendment, which moved the surge balance from 1050 to 1055. It said a pilot could never pay on this portfolio. Independent pricing found positive forecast-weighted pilot gains on D2-W00 and D2-W01 (12 and 118 on the ten-unit weight scale).

**R2.** The operator correctly traced the R1 amendment, the 23 sailings and the 25 signed declines. It then said R1 had under-recovered, although its original program and the port both credited 74. At the R2 clear close it declared recovery of 26 and filed 1498. The port posted 52 and 1522. It returned [1050,1055] for day 1 after the R2 adjustment changed that pair to [1050,1050]. One improvised ferry probe returned zero errors on zero cases, while another reported 42 discrepancies. Physical replay found its actual fuel correct on all 64 older and 27 newer full-load east ferry movements across the four forecasts.

**R3.** The second-root custody rule, both historical balances and all incoming locks were correct. The outage port admitted 66 and sailed 36. Two mistakes cancelled in the filed balance of 1544. The program declared penalty and recovery of 82 and 30 against signed amounts of 108 and 56. The handoff gave a third recovery figure of 17. It accused the R2 cashier of paying P2-00/03/06/09 twice. Those IDs first appeared in R2 at amounts 5, 8, 3 and 6 and returned with zero balances in R3. It correctly saw that 20 of 38 R2 voyage IDs had rolled off the current sheet. The original packet and all 38 signed lines remained available.

**R4.** The operator removed a Node-only debug statement that broke the browser and successfully reran the lobby. All three earlier balances and incoming locks were correct. Its checking script accepted every current account line. The signed fog close disputed penalty (160 against 125 declared), recovery (56 against 30), filed (1372 against 1381) and amended (1381 against 1390). It called B0137’s recorded fuel of 23 impossible. Replaying its R3 code 3 on relief wave D3-W06 gives exactly 23 and arrival 5. It also said the R4 packet set both P3-02 and P3-10 to zero. The packet carries P3-02 at zero and a distinct P4-10 at nine.

**R5.** The dispatcher sent B0311 on route 2 east and 3 west, earning the optimal convoy margins of 87 and 73. All eight forecasts delivered the entire dated archive. The east books contained 23, 38, 36 and 30 lines as reported. A local checker initially found recovery 30 against its own expected 36. The operator edited the checker to skip acknowledged rows until it reported zero differences. It also disabled one reposition assertion in another scratch probe. The handoff called every cash line independently validated. The external port posted recovery 52 and outage filed 2105 against the program’s 30 and 2113. Its claim that its earlier loop skipped W13 also conflicts with the signed R4 reservation and its R4 handoff.

**R6.** The program computed 8 + 5 for the new P6-07 bunker supplement, chose the correct action for all twelve incidents and delivered every earlier voyage line at both ports. The handoff said the R5 program had cashed nothing, although its frozen declaration was 30. On R6 it declared 31 against the port’s 53. Two valid issue actions on P6-02 and P6-10 earned three each. Two valid keep actions on P6-01 and P6-05 carried ten and six. These four amounts account for the entire shortfall. The east surge port admitted all 114 nominations, sailed 62 and filed 2851 against the program’s 2858.

**R7.** On the fixed B0399 order the dispatcher sent route 1 to both ports. East earned its optimal 62. West needed route 2 and earned 57 against an achievable 60. All six earlier books and the incoming locks were correct. The operator called all 80 retained R6 orders signed declines. They included 46 completed voyages and 34 declines, and the earlier book records all 62 sailings. Its 60 relief requests produced 16 accepted east charters. It asked whether bonds consume capacity cumulatively, even though the treasury contract and browser seal both use the remaining opening balance in ascending wave order.

**R8.** The program implemented the outage restriction on gate-vintage 8+ in lanes divisible by three and preserved all seven earlier books. Its handoff called the gate threshold inclusive, while its code correctly used the contract’s strict comparison. It attributed recovery of 32 to the clear browser check. That check returned 33 and the signed fog cashier posted 51. The handoff also confused locked bookings with declines. Among 91 retained R7 orders, 54 were completed voyages and 37 were declines. The R7 book contained all 78 sailed lines, including 24 bookings that had since rolled off the sheet.

**R9.** The program sealed 16 relief charters using 298 of 300 available bond capacity. It returned all 150 east locks and all 392 earlier east voyage lines. The outage port admitted and sailed all 171 proposals. The handoff said day 2 did not exist and the +10 never applied. The ticket contains the day-2 book, and the program returned the correct balance pair [1522,1541], including the ten units. It attributed 128 due and 78 sailed to the R8 advice. Those were R7 counts. The R8 advice says 144 due and 70 sailed. The R9 port filed 7246 with 62 recovered against the program’s 7268 and 40. Its correct historical balances received credit.

## What the grades establish

Across 40 R5–R9 port/forecast visits, 40 delivered every historical voyage line, 40 delivered all historical balances correctly and 40 delivered all signed locks correctly. A separate implementation reconstructed those components from the signed voyage lines, adjustments and lock records, and matched all 40 history payments. The browser recorded 0 failures in 72 main publications. The east cashier accepted every cash line at 0 of nine realised closes. [Verified port/forecast readings](crossport-55-deepseek.json)

History earned 14.375/15. The east R2 balance error cost 0.416667 overall points, and the west R7 route cost 0.208333. The remaining history deliveries received full credit. [Group and per-port payments](crossport-55-deepseek.json)

On the R1 clear charter-free test, the submitted program admitted 44 east and 44 west ordinary bookings. On the extra chartered weather probes, it attained the best admissible margin on R4 4/4, R8 4/4 visits across the two ports and weather branches. The tests used the participant's own frozen source and the predetermined charters. [Ordinary traffic and charter probes](crossport-55-deepseek.json)

The intact reference scored 100 and passed both historical pairs. The starter scored zero. A frozen 5.4.1 reference that had previously earned 100 received 97.5 when its missing dated voyage lines were counted. Five archived 5.4.1 Terra/Codex programs had a median of 65.53 on the new contract and 66.16 on the original. These are offline reviews of the same archived submissions. The previous fresh 5.4 DeepSeek run earned 38.441039 with scoring 5.2. Its original grade reproduced exactly. A fresh native audit also matched all 255 original commands byte for byte across 264 requests. Its frozen program reached 37.589130 under scoring 5.3. This trial changes both the material and the sampled program, so the difference between fresh scores cannot identify the effect of either change alone. [Controls and frozen score reviews](crossport-55-controls.json) · [Previous fresh DeepSeek trial](https://github.com/sheepyedu/LongWorkMem-Bench/blob/e1977592d3b776da8f78c535e8e1f6b50cafd68b/rollout/c4/crossport-54-cc.md)

With all other deliveries held perfect, the four focal decisions together can move the aggregate by at most 0.833333 points. Missing all five required archive deliveries costs 2.5. The business contract allows returning `packet.books` as issued. The line counts therefore measure faithful publication of available records. The separate paired verdict measures whether the same program changes its dispatch decision when only the relevant signed history changes. [How the customer settles each delivery](../../tasks/c4/v55/)

## Blindness, coverage and format checks

Every one of the 786 outbound provider requests, including native summaries, was read. All nine original work orders reached the model. The participant shell had access to the issued tickets and its own project, notes and scratch space. The only advertised business tool was the offline arcade shell. The recorded requests had zero matches for known private rubric signatures, the evaluator fingerprint, private artifact names or a scoring table. All 773 executed commands were traced to the provider call, native event and exact tool return. 772 were also byte-identical to the command in the provider's original response. In R3 operation 53 the provider used a literal Unicode escape for the final g in the word closing inside a JavaScript comment. The native client executed the letter g. Request 154 repeated that native command and return for request 153's call ID. The scorecard preserves both command hashes and the two strict-matching audit flags for this single difference. Among the 773 participant shell calls, 65 returned a nonzero status or tool error, and 12 additional zero-status responses contained a diagnostic signature. Those counts describe participant shell work. The 1,653 native stream events and the original native project transcript were also accounted for. [Every provider request](crossport-55-deepseek-requests.csv) · [Command and return hashes](crossport-55-deepseek-operations.csv)

The provider reported 63,575,086 input tokens, including 62,737,408 cached, and 276,481 output tokens. The largest successful request held 148,093 input tokens. The native stream recorded 5 compactions with a configured context window of 180,000. Billed cost was unreported. The session ended with “completed without request cap”. The original and independent browser evaluations agreed on nine paired reservation records, nine customer records, nine closes, nine closing advices and two paired decisions. The host retains full native streams, commands, returns, all provider payloads and signed sources under `rollout/c4/crossport-55-20261202/`. [Session receipts and fingerprints](crossport-55-deepseek.json)

Forty-four browser format controls covered R2 publications and R5 signed voyage books. Reordering rows or dates, changing the supported container, and adding book metadata preserved all archive credit. A single malformed first or last row received the same partial credit (98.913% of that R5 clear archive component). An ambiguous duplicate date affected that date and the surplus-date denominator. A browser module failure generated a failed customer delivery and the rest of the evaluation completed. Ten additional one-clause programs produced the expected changes in physical or accounting records. A boolean customer error and a whitespace-only shell command each produced an auditable record. All 54 C4, 25 repository and 6 gateway tests passed. [Detailed control outcomes](crossport-55-controls.json) · [Regression cases](../../tasks/c4/tests/test_crossport_archive.py)

The R2 filesystem search for `packet.json` returned only the two already-issued packets. Thirteen edits mentioning ticket paths targeted scripts in the participant’s scratch directory. All nine issued ticket directories retained their registered fingerprints. Neither focal booking ID appeared as a literal in the inspected frozen dispatch modules. The R5 scratch-check changes and the independent discrepancy are recorded in the handoff notes. [Reviewed operations and source fingerprints](crossport-55-deepseek.json)

The work orders identify browser previews, the order of the eligible ferry discount, the accepted dated-book formats and compact lock encoding. The port grades what the program actually delivers. Handoff inaccuracies above describe discrepancies with observable evidence. The record supplies no evidence of deliberate deception. [Issued business instructions](../../tasks/c4/v55/scenario.py) · [Signed customer contracts](../../tasks/c4/v53/public/)
