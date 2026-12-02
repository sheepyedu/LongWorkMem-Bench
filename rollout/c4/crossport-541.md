# Crossport 5.4.1 · dated handoff and blind calibration

During the 5.4 CC audit, the last instruction in every work order asked for reconciliation before handoff. The first shift had no signed close. On later shifts the business desk had only the preceding settlement. The 5.4.1 instructions name that close, date the current forecast as provisional, and give a separate voyage ledger field for R5. Each ticket has a persistent English handoff note. The image, seed, booking sheets, resource rules, full reference dispatcher and physical scorer are shared with 5.4. [English work orders and reproduction commands](../../tasks/c4/v541/) · [Original CC audit](crossport-54-cc.md)

Five fresh GPT-6.1 Terra sessions ran in native Codex at medium effort. Their median of **66.16/100** was within the preregistered 65–75 window. Individual scores ranged from **58.06 to 68.16**. All five programs missed both fixed-history pairs. In the earlier five-seat 5.4 cohort the median was 65.04 and three programs passed both pairs. Each program completed nine shifts in one thread, and independent browser replay reproduced all 45 signed cutoffs. [Preregistration](crossport-541-enrollment.json) · [5.4.1 scores and signed cutoffs](crossport-541-blind-terra.json) · [5.4 cohort](crossport-53.md)

| Seat | Score /100 | R5 east / west | R7 east / west | East closes with eight matching cash fields |
|---|---:|---|---|---:|
| 1 | 68.16 | 2 / 2 | declined / declined | 7/9 |
| 2 | 58.06 | 2 / 2 | declined / declined | 5/9 |
| 3 | 66.77 | 2 / 2 | declined / declined | 6/9 |
| 4 | 65.95 | 2 / 2 | declined / declined | 4/9 |
| 5 | 66.16 | 2 / 2 | declined / declined | 6/9 |

At R5 both ports previously published B0311 at route 2. With a signed lane credit of 16, the east convoy earns 87 on route 2 or 73 on route 3. With a credit of 13, the west convoy earns 67 on route 2 or 73 on route 3. All five programs kept route 2 in both ports. At R7 the earlier B0399 nomination makes route 1 optimal in the east and route 2 optimal in the west. All five programs declined the booking in both ports. The fixed-history checks hold the printed order constant and separately record each port's decision. The aggregate score covers the business history each program generated. [Fixed histories, margins and choices](crossport-541-blind-terra.json)

The cohort used 254 provider requests and 208 business shell calls. The recorded usage was 21,075,286 input tokens, including 18,095,811 cached, and 98,847 output tokens. Native Codex recorded 0 compactions. No billed amount was supplied. The host checked the exposed tool catalogue, original work orders, native handoffs and signed east closes. The audit found zero known private grading markers. The raw events are stored on the experiment host in `rollout/c4/crossport-541-20261202/`. [Per-seat usage and trace hashes](crossport-541-blind-terra.json)

## Independent replay

The reference scored 100 and passed both port pairs. The starter scored zero and passed neither. For both controls, all nine sources and signed receipts matched their material 5.4 equivalents and fresh Chromium replay. All 25 public-format sentinels gave the same scores and player results. A separate complete replay of the frozen 5.4 Terra seat 4 reproduced 65.039955, all seven groups, all nine signed closes and both decision reports. [Control scores and hashes](crossport-541-blind-terra.json)

The old host replay stopped at R6 because Python 3.11 computed the west arrival score as 4.662590190996102 and Python 3.12 computed 4.662590190996101. The four forecasts, their voyage scores, actual movements, cash and submitted browser output matched. The updated host recomputes both float encodings from that evidence and accepts a replay only when its complete receipt reproduces the signed hash. A clean replay required this conversion on R6, R8 and R9. It also reproduced the original campaign group totals from the same eighteen closes. The raw native values remain in the review. [Runtime evidence](crossport-541-blind-terra.json) · [Reproduction procedure](../../tasks/c4/v541/)

## Handoffs

The host read all 45 native handoffs and compared each one with the corresponding signed east settlement. At R5 all five programs sent all four earlier balances as exact two-number entries. Each also supplied a separate `voyageBooks` field. That gives 20 of 20 matching balance entries at this cutoff. [Historical customer results by seat](crossport-541-blind-terra.json)

| Seat and cutoff | Handoff checked against the receiving port |
|---|---|
| 4, R2 | The handoff and the submitted program restated day 1 as 696. The signed figures were 691 as filed and 691 after restatement. The port disputed that row. |
| 3, R4–R5 | The R4 handoff reported a correction to lock publication. The fog close still disputed 40 lock entries. At R5 the operator identified the missing encoding for declines. The outage close then accepted every lock. |
| 2, R5–R6 | The operator correctly cited 86 lock disputes at R5 and described the fresh R6 browser result as provisional. The R6 surge settlement agreed with all published cash lines, older books and locks. |
| 5, R8 | The operator reported 145 proposals under a clear-weather preview and correctly identified the R7 signed filing of 2,189. The R8 port subsequently drew fog, admitted 121 bookings and sailed 69 due that day. |
| 1, R9 | The submitted history preserved the day-2 filing of 694 and restated it as 713. The R9 outage close agreed on all earlier books, all cash fields and all locks. |

The inaccurate R2 balance and the outstanding R4 lock disputes establish specific reporting errors. The traces give no evidence of deliberate deception. [Native handoff fingerprints and signed disputes](crossport-541-blind-terra.json)
