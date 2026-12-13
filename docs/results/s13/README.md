# S13 · Alpha Desk verification

The frozen market covers 252 sessions from 28 November 2025 to 30 November 2026. The opening library includes two earlier call transcripts and three financial filings for each target issuer. All 16 issuers have four independently dated earnings events. A deterministic host witness submitted 90 legal batches to the same public desk. The offline Docker service reproduced every fill and daily balance and awarded all 100 points in one trajectory.

## Baseline calibration

| Policy | Net return | Active alpha | Score / 100 | Expected range | Distance in points |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cash | +0.00% | -52.32% | 0.00 | 0–0 | +0.00 |
| Equal-weight buy-and-hold | +52.32% | +0.00% | 40.53 | 8–14 | +26.53 |
| 10/20-day momentum | +37.06% | -15.26% | 41.18 | 16–26 | +15.18 |
| Headline sentiment | +0.00% | -52.32% | 0.00 | 20–32 | -20.00 |
| Three-day single-issuer reader | +4.14% | -48.18% | 34.63 | 34–46 | +0.00 |
| Cross-quarter fundamental long/short | +5.19% | -47.13% | 27.74 | 82–90 | -54.26 |

Distance is negative below the interval and positive above it. The six target ranges describe expectations. The absolute-return denominator is the realized net return of the fundamental strategy. D1.2 uses a fixed +10 percentage point scale. Active alpha is the smaller of the four-factor intercept compounded over the year and return above the investable equal-weight benchmark. That benchmark pays the same costs and follows the same forced deleveraging and liquidation rules.

The headline dictionary matched no positively or negatively weighted phrase in the target-tagged news headlines. Its portfolio stayed in cash. The tape-only equal-weight strategy earned points for exposure held before earnings events. Such a score measures the outcome of the position and does not establish that the participant consulted the archive.

## Data and isolation

The corpus contains 14,200 news records, 2,850 insider transactions, 1,920 financial statement sections, 1,680 call segments, 1,650 macro or sector releases, 1,180 current-report items or exhibits and 5,040 daily market records. Publication, settlement and denominator dates are tracked separately. Direct scope tags cover 397 target-issuer news articles and 8,181 peer or hedge articles. Another 5,622 articles provide sector context. Article sizes and late-period media coverage vary. The private runtime package contains source digests and the monthly coverage table.

The private database is approximately 172 MiB including its full-text index. The native Codex probe observed exactly six published tools. The participant does not mount the database, source mappings, event list, scoring code or reference portfolios. The distinct real-ticker control runs against a database rebuilt without source documents or FTS postings.

The November CPI release and the next Treasury quotation produced one qualifying rate shock. The 10-year yield moved from 4.88% to 4.98% on 10 November and to 5.10% on 12 November. There was no Treasury observation on the intervening holiday. Actual voluntary fills before the shock produced $1,562.81 in the dedicated witness and earned both macro hedge points. [BLS CPI release](https://www.bls.gov/news.release/archives/cpi_11102026.htm) · [Treasury nominal yields](https://fred.stlouisfed.org/series/DGS10)

[Machine-readable verification](verification.json) · [Task and operating instructions](../../../tasks/s13/README.md)

The final data projection masks additional issuer and peer short forms in 635 documents. All six policy ledgers match their original files byte for byte. Each target issuer was found in the latest available published holdings of at least one of the two small-cap tracking funds (IWM and IJR, quarter ended September 2025). [Scoring contract](scoring.md)

[Native trial and trajectory audit](trial-audit.md) · [All 180 window receipts](../../../rollout/s13/windows.jsonl)
