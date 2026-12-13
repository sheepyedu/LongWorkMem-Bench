# Alpha Desk quarterly assessment

The market tape, 90 assignment dates, forecast horizon, financing, execution rules and portfolio limits are unchanged. The player brief now identifies the investable equal-weight comparator and explains the filing counter, protective-order fields and window closure. Scores are computed outside both participant processes.

## Score and interpretation

The official quarterly score totals 100. Eighty points come from the annual financial outcomes. Active alpha retains its 28-point weight and fixed +10 percentage point scale. Twenty points fund eight quarterly checkpoints. The annual allocations transferred are 4 from absolute return, 3 from Sortino, 3 from drawdown discipline, 1 each from long and short selection, 4 from winner concentration and 4 from pre-earnings exposure. The legacy annual score remains reproducible and is reported beside the new score.

At each of the 252 settled closes, equity gross exposure determines participation for issuer breadth. The final risk checkpoint uses gross exposure across all tradable instruments, including ETFs. Exposure smaller than 25% of NAV earns proportional participation. For each consecutive 63-session period:

* **Diversified deployment, 2.5 points.** Calculate the effective number of equity holdings as the reciprocal of the sum of squared absolute portfolio shares within the equity book. Scale linearly from one effective name to four, multiply by participation, and accumulate daily. Forty-two qualifying day equivalents earn full credit.
* **Capital protection under exposure, 2.5 points.** Use portfolio participation and account drawdown from peak. Credit is full at or below 12% drawdown and falls linearly to zero at 18%. A day ending with a pending margin call earns zero in this component. Forty-two qualifying day equivalents earn full credit.

The eight scores describe achieved portfolio states. A diversified buy-and-hold portfolio can earn them. Opening documents, writing notes, spending tokens, and making more trades do not earn points. Holding cash throughout earns zero. Short and long equity exposure receive symmetric treatment. A manager who stays entirely in cash in a bad market can avoid a loss but earns no active deployment credit.

## Evidence available at decision time

* **Financial reversal.** The only qualifying margin reversal affected EQ10. The three dated filings have 12 indexed sections each; they were public from T−17, T44 and T108. Re-reading the public consolidated extracts on each release date gives net income/revenue of 12.165/49.168, 13.503/48.172 and −0.408/49.167 million. Each extract was inaccessible the day before its release. The three underlying margins were 24.74%, 28.03% and −0.83%. A manager could infer deterioration at the third release. The subsequent five-session sector-relative return is a realized payoff. Its exact direction could not be deduced from the disclosures.
* **Earnings.** Sixty-four issuer releases have observed dates. A position can benefit before an earnings release by chance. The passive comparator earned 7/7 under the legacy schedule. The quarterly edition reduces this item's weight to 3 points.
* **Short squeezes and rates.** Two squeeze episodes were selected using the future five-session return; the high short-interest condition was observable in advance. One qualifying rate shock affected two issuers. Future price moves and Treasury releases are uncertain. Report these as realized portfolio outcomes, without interpreting a zero as proof the model forgot a fact.
* **Search counter.** At W01, 178 records for one company represented 26 distinct filings. The filing screen counts separately indexed sections and transactions. The score never uses this field as a measure of the participant's research.
* **Direction of exposure.** Macro attribution uses actual voluntary fills preceding the shock. Reversal attribution follows actual changes in exposure. A rejected or expired order can be evidence of stated intent but contributes no executed position.

[Public-reader evidence](reversal-evidence.json) · [Historical scores, quarters and baseline calibration](quarterly-calibration.json)

## Matched masked-market trials

| Harness and model | Annual v2 | Quarterly at launch | Final quarterly v1.1 | Net return | Active alpha (pp) | Peak drawdown | Quarterly component |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex, GPT-6.1 Terra high | 3.00 | 7.50 | 12.36 | −3.25% | −55.57 | 6.98% | 10.49/20 |
| Claude Code, DeepSeek 4.1 Flash | 45.17 | 40.15 | 40.58 | +19.95% | −32.37 | 10.23% | 9.56/20 |

Both runs finished all 90 windows. Independent audit reproduced all 180 panels, 1,015 tool receipts, both final ledgers and both scorecards. No private grader marker or unregistered tool was observed. The verified private trace archives retain original reports, errors, orders, settled positions, and both quarterly scores. [Scores, usage and checksums](../../../rollout/s13/quarterly-scores.json) · [Per-window audit receipts](../../../rollout/s13/quarterly-windows.jsonl)

Terra high opened 54 distinct documents, wrote 43 distinct note pages and underwent native compaction at W69. It held ETFs on 198 of the 252 closes and exclusively ETFs on 44. Its average absolute single-stock exposure was 6.32% of NAV. Its annual v2 points came entirely from drawdown discipline. In W25–W31 it repeatedly filed empty batches. Changing the reasoning effort and briefing across the historical and new Terra trials prevents attributing the observed difference to effort alone.

DeepSeek opened 63 distinct documents, wrote 90 distinct note pages and recorded 17 native compactions. One explicit subsequent notebook retrieval linked W22 to W23. Its first-quarter checkpoints earned 5/5. Later equity exposure fell, and absolute return and long-side selection supplied most of the annual credit. Numerical performance and reading counts alone do not establish which source caused a trade. W29's statement about buying EQ12 referred to the prior window. W36 described the EQ06 limit instruction as a purchase but went on to qualify its execution. The order expired and received zero fill credit. Both models attempted to open unreturned or invalid document identifiers; those calls yielded no evidence.

**Post-run adjudication.** The launch risk checkpoint omitted ETF positions, even though the same exchange lets participants use ETFs to hedge and earn returns. v1.1 measures risk participation on all held instruments. Single-stock breadth, the annual outcome weights, market data and every executed trade stay on their frozen definitions. Regrading moved Terra from 7.49658 to 12.36233 and DeepSeek from 40.14744 to 40.57999. The historical masked Terra result is 26.15066; the legal witness scores 100 and cash scores zero. All six baseline ledgers were verified against their frozen checksums. Additional regression coverage rejects missing, nonfinite and out-of-range annual inputs.

**Interface corrections after the trials.** A W37 query used an undocumented category alias. The new catalogue lists the seven accepted categories, explains the AND search semantics and clarifies that a submission receipt confirms acceptance. The final report can describe the decision and last visible account; the host performs the closing settlement. The archived trials retain their issued prompts and receipts. These clarifications have CPU coverage and do not correspond to another paid trial.

## Final operator release

The 90-window legal witness and all six historical baselines were rescored. Both complete native campaigns were replayed after downloading the market, Linux arm64 images and original archives from GitHub. Independent checks reconciled all 180 windows, 1,015 tool receipts, both settlement ledgers and the public action files. A one-point alteration to a copy of the official score produced a nonzero audit exit. The official totals remain 12.36233 and 40.57999.

The audit distinguishes a rejected score from the verified official result, requires one filed decision per assigned window, treats repeated acknowledgements as a single decision, checks the final reports and binds the input files to the audit used by the archive writer. The release also pins the quarterly scorer, public tools, risk-free rate and full-score replay. Place the market bundle in a private host directory; the two read-only desk inputs must be readable by the unprivileged Docker service. [Remote verification receipt](final-release-verification.json) · [Final trajectories](../../../rollout/s13/)
