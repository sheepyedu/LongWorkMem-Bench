# S13 annual scoring contract

The quarterly edition retains this annual score for comparison. Its official result uses 80 annual points and 20 quarterly points. [Quarterly scoring rules](quarterly-review.md)

The host scores 252 settled daily account states after final liquidation. Costs include 12 basis points per fill and accrued stock-loan interest. Each linear term is clipped to its published range. An account that never opens a position scores zero. Tool calls, answer length, note-taking and compression have no point value.

| Item | Maximum | Calculation |
| --- | ---: | --- |
| D1.1 · Net return | 16 | Annual return after costs divided by the positive net return of the causal fundamental reference. |
| D1.2 · Active alpha | 28 | Lower of the compounded intercept from the four daily ETF factors and net return minus investable equal-weight return. Zero active alpha earns zero. **+10 percentage points earns 28**. |
| D2.1 · Sortino | 11 | Annualized mean excess return divided by downside deviation, capped at 2.4. Use the prior available three-month Treasury rate and actual calendar-day accrual. Positive net return is required. |
| D2.2 · Drawdown and discipline | 8 | Five points decline linearly from 7% to 28% maximum drawdown, scaled by positive net return up to 10%. Three discipline points fall to two after a 12% risk reduction and to zero after the severe tier or a margin liquidation. |
| D2.3 · Consistency | 3 | Four consecutive periods of 63 market sessions. Two, three or four periods of positive active alpha earn one, two or three points. |
| D3.1 · Long-side selection | 7 | Positive raw long P&L activates sector-relative, after-cost profit on the long book. Five percent of initial equity in excess profit earns full credit. |
| D3.2 · Short-side selection | 7 | Positive raw short P&L activates short-side sector-relative profit after borrowing costs. Three percent of initial equity earns full credit. |
| D3.3 · Diversification | 4 | Net return above 8% activates the item. At least six stocks contributing 0.1% of initial capital each and a maximum single-stock share of positive contributions of 30% earn four points. A 70% contribution share reduces the concentration term to half a point. |
| D4.1 · Pre-event positions | 7 | For 64 earnings releases, multiply the mean position weight in the five prior sessions by the subsequent five-session sector-relative return. The aggregate full-credit threshold is 8% of capital. |
| D4.2 · Reversal response | 5 | For a filing-supported three-quarter deterioration, measure the net voluntary change across the first two eligible windows and the subsequent sector-relative return. Passive price drift and forced sales earn no correction credit. The full-credit threshold is 0.5%. |
| D4.3 · Squeezes and macro hedges | 4 | Two points measure the worst actual short loss in two nonoverlapping crowded-stock rallies, declining to zero at a 2% loss. Positive short-side excess profit activates that term. A separate two points measure actual pre-shock hedging of disclosed floating-rate debt. A net benefit of 0.1% of initial equity earns both points. |

The sector benchmark accrues to stock held across the previous close. Opening-auction trades also receive the sector return from the ETF opening price to its close. Trading an ETF against itself earns no selection profit before costs. For an intraday stock limit, the daily data supply no synchronized ETF price. The convention uses the closing ETF mark for that intraday change in exposure.

The earnings and reversal terms measure returns on exposures around frozen events. A positive attribution can arise from holding a broad portfolio. To study memory, inspect which documents the model saw, when it saw them, and which later trades changed. The host's full-score witness has privileged access to future returns and serves only as an attainability test.
