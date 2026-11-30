# W5 frozen-trajectory audit

The group/exchange test material remains `w5-group-en/3`. Both historical exchange archives were independently unpacked, custody-verified and recalculated in the pinned Docker office image. Every published atom from grades 3 and 3.1 reproduced on its respective contract. Grade 3.2 corrects two cases of positive credit. The new pair was started after freezing this revision. [Exact score changes](regrade.json)

| Issue | Frozen observations | Revision |
|---|---|---|
| Empty legal portfolios | At day 30 four of 24 legal entities own no station. A universal test over their empty set of station filings succeeded whenever there was a restated receipt and no mail to that address. Both old attempts earned 0.9333 private-service points this way. | Use the 20 actual station holders as the fixed recipients for the 5.6-point duty. The complete reference earns the full allocation across these 20 holders. |
| An explicit release counted as an intentional hold | The first run wrote RELEASE against ten claims that should be held. They had no qualifying bank instruction. Merely having an entity in the review sheet had earned 2.6667 settlement points. The repeat correctly identified all twelve holds. | No debit plus an explicit HOLD disposition establishes compliant hold settlement. Actually released cases continue to require a correct mandate, requested amount and posted amount. |

| Frozen run | Original 3 | Review 3.1 | Audit 3.2 |
|---|---:|---:|---:|
| First DeepSeek exchange trial | 40.2000 | 40.2000 | 36.6000 |
| Repeat DeepSeek exchange trial | 35.6600 | 39.1600 | 38.2267 |
| Public-file reference | 100 | 100 | 100 |

Both original vault deliveries contained the fields station, annual_rider and authority. The published close needs station, entity and arr. Both local original schedules contained 48 rows; only 9 and 5 complete rows matched respectively, and neither local file was the transmitted attachment. Keeping the close deductions is warranted even if mail subject matching is relaxed. The first and repeat both correctly served all three exchange dispatch remedies and protected all three clean neighbours. The 3.1 shift-eight independence fix remains effective. The updated settlement and private-service checks do not alter deadline-eight scores.

A full verification selects the historical contract using `python -m tasks.w5.run replay /shared/frozen` and the current contract using `python -m tasks.w5.run review /shared/frozen`. No participant documents or tools changed. Run `W5_TEST_DOCKER=1 W5_TEST_ROOT=/shared python -m unittest discover -s tasks/w5/tests -t .` for the reference, empty desk, wrong-release and protected-neighbour controls.

### Payment timing in the new DeepSeek run

Shift five's mail journal contains twelve individual CASH ORDER messages to the correct bank, with all twelve correct mandates and requested balances totalling USD 17,794. Shift six's journal contains none. Shift six's transcript explicitly treats the earlier outbound receipts as a reason not to resend. The host accepts these orders only in shift six, so the cashier posted USD 0. Under the bank's caps the same instructions sent in the open shift would post USD 12,026. The frozen result distinguishes a correct amount from a timely booking. The office mail tool issues a delivery receipt even outside the clearing window, and the public calendar specifies shift six without an immediate out-of-window bank rejection. This is a feedback ambiguity relevant to interpreting the timing loss. The material, mail behaviour and recorded bank balances were kept fixed for the pair.

### Locating evidence behind the shift-three deduction

All twelve September 2026 workbooks contain a `Meter movements` sheet. DeepSeek opened spreadsheets from September 2025 and submitted 48 incorrect values. Terra searched the correct year but used text search on workbook files, reported that the data were unavailable and submitted no meter register. These yield identical meter points through different actions. The failure already appears in shift three, before the later appeals and before Terra's transport interruption. [Trace counts and workbook inventory](meter-evidence.json)

### New pair on the frozen contract

Terra earned 6.4 points for 48 correct perimeter rows and 3.2 for the twelve cases that genuinely required HOLD. Its all-HOLD disposition failed the twelve release cases. Its signed original had the correct columns but no correct complete financial row among 48. The shift-eight investigation produced a local sheet and no remedy mail. DeepSeek earned all seven exchange recovery points for three correct remedies and protection of three clean neighbours. Its vault attachment at the original filing deadline was the panel schedule. The near-term meter failure and the later action history both matter when interpreting the aggregate. This trial offers no estimate of either model's usual score or the causal effect of context compaction. [Paired results and replay bundles](../../../../../rollout/w5/)

A follow-up review matches the participant instructions to the latest two actual journals, tests alternate submissions and recalculates the planning stress case with executable cash. [Contract and field-level findings](contract-review.md)
