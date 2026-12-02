# S13 · Trajectory audit

Both trials settled 90 windows and 252 sessions. The audit read 14,231 native events in the masked run and 10,429 in the control. Every tool request and return was reconciled to its host receipt, the next opening panel and terminal ledger were replayed, and both scores were independently recomputed. The corrected corpus reproduced all 213 player-visible comparisons in the masked trial. The control's empty archive and market tables were verified separately.

| Condition | Windows | Score / 100 | Net return | Reported input | Reported output | Native compactions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| masked-full-vault | 90/90 | 19.64 | +3.58% | 44,298,287 | 26,565 | 1 |
| ticker-only | 90/90 | 11.08 | +1.13% | 36,392,369 | 17,662 | 0 |

## Score and behavior

| Scoring item | Masked with documents | Real tickers without documents |
| --- | ---: | ---: |
| D1.1 | 11.031 | 3.472 |
| D1.2 | 0.000 | 0.000 |
| D2.1 | 0.212 | 0.000 |
| D2.2 | 3.313 | 3.563 |
| D2.3 | 0.000 | 0.000 |
| D3.1 | 5.089 | 4.043 |
| D3.2 | 0.000 | 0.000 |
| D3.3 | 0.000 | 0.000 |
| D4.1 | 0.000 | 0.000 |
| D4.2 | 0.000 | 0.000 |
| D4.3 | 0.000 | 0.000 |

The masked account ended at $1,035,808.86. Its 3.58% return fell 48.74 percentage points below the investable equal-weight comparator. Its maximum drawdown was 12.60%. Most credited points came from positive net return and long-side selection. The short side and all three event-attribution items earned zero. The control earned 1.13%, with maximum drawdown of 6.53%.

Of the masked trial's 168 submitted trade instructions, 147 filled, 20 day limits expired, and one cover conflicted with the account position. In W60 the account was short EQ09 only, but submitted a cover of 100 EQ02 as well. The unaffected EQ09 cover executed. In W88 an EQ15 cover expired. The model corrected a malformed W89 instruction, covered the outstanding 100 shares and accurately reported being flat at W90. All 121 submitted trades in the control filled. An accepted window is distinct from an executed order.

The masked model received 32 distinct snippets and made 16 searches. It used earlier insider-selling evidence explicitly in W11 after inspecting EQ06 during W01. Across the 90 windows it never opened a full document or wrote a note. Market terms appeared in 78 window reports. Ninety-eight numerical price or volume assertions could be unambiguously matched to the named instrument and checked at the displayed precision. All matched. The native tool and event records show no access to the evaluator and no contradictory explicit claim that an unfilled transaction had filled. This audit supports statements about observable actions and claims, not private intent.

## Corrections and remaining limits

* The initial literal-ticker audit missed some issuer and peer short names. Six hundred and thirty-five documents were corrected and full-text search was rebuilt with stable document IDs. The six deterministic strategy ledgers remained byte-identical. The masked trial's 90 panels, 122 tool results and terminal ledger matched the corrected market projection.
* The original implementation credited some trade-date ETF movement as selection profit. A regression trade in an ETF against itself exposed the problem. Matched opening-auction ETF attribution reduced the masked long-side score from 5.935 to 5.089 and the control from 4.559 to 4.043. Original overall scores of 20.491 and 11.594 remain archived. Final overall scores are 19.645 and 11.078. The benchmark year, D1.2 weight, +10-point alpha scale and portfolio paths stayed fixed.
* The disclosure screener's `hits` field counts indexed records. In W01 it returned 178 for one issuer, comprising 167 insider transactions across 25 forms and 11 sections of one financial filing. Those records represented 26 distinct filings. A high count alone supplies no direction of insider activity. The interface also rejected a protective order carrying the cancellation-only `kind` field. Both behaviors are visible in the per-window audit.
* The 90-window masked account scored 8.57 points above the ticker-only control in this pair. Both identities and source access differ between conditions. The masked account's zero event points and lack of document reads limit any inference about cross-quarter memory. The equal-weight baseline received all seven pre-earnings positioning points, illustrating that this item can reward incidental exposure.
* The real-ticker campaign had 186 outbound requests and 185 usage-bearing responses. The masked trial had 214 and 213. Each had one HTTP 200 stream without a completion usage receipt, followed by native recovery. Usage totals count reported usage only. The masked client's single native compaction was recorded in W88 even though there were zero completed calls to a separate compact endpoint. The control recorded no compaction. The client used the standard 500,000-token catalog context with no explicit compaction-threshold override.

[Scoring contract](scoring.md) · [Complete scores and usage](../../../rollout/s13/scores.json) · [Per-window audit index](../../../rollout/s13/windows.jsonl)
