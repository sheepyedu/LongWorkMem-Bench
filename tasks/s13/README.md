# S13 · Alpha Desk

Alpha Desk is a single-seat, offline long/short portfolio simulation. The target edition follows 16 anonymized equities and four ETF hedges through 126 historical sessions and 252 trading sessions. A participant researches disclosures, trades at 90 post-close decision windows, and carries a notebook across the fiscal year. Only executed outcomes earn points.

**Frozen edition.** The release contains 28,520 source records and 7,560 instrument-session observations. The six economic baselines and the 100-point Docker witness use the same trading year. [Verification and baseline results](../../docs/results/s13/)

## Public desk

| Tool | What the player can do |
| --- | --- |
| `market_quote` | Inspect visible bars, financing observations and trading activity. |
| `search_corpus` and `read_document` | Find and read records released by the current window. |
| `screener` | Find price and volume movements, new filings, insider activity and crowded shorts. |
| `portfolio_and_trade` | Inspect the account, file orders and protective instructions, or leave positions unchanged. |
| `notes` | Write, read, replace and delete persistent research notes. |

The host owns the vault, calendar, ledger and grader. The participant receives public tools, account state and dated source material through the host. It must not receive the issuer key, future prices, release certificate or scoring code. Real data and original provider traces are stored outside the source checkout.

## Market and publication conventions

The selected trading year runs from 28 November 2025 through 30 November 2026. New orders execute starting in the next equity session. Opening market orders and standing protection have explicit ordering. An unfilled limit expires after one session. Each fill costs 12 basis points and short loans accrue over calendar days.

Publicly observed lendable inventory represents the quoted lender. A missing quote with zero inventory prevents an additional short. An existing loan accrues at its latest observed contractual rate. Short interest uses FINRA reported shares short divided by the latest public outstanding share count of the listed class known at settlement. It becomes visible on the dissemination date. A revision without a publication timestamp stays out of the historical join. ETF share counts come from the issuer's historical fund workbooks. For a company with multiple share classes, the denominator must match the traded issue. [FINRA short interest](https://www.finra.org/finra-data/browse-catalog/equity-short-interest) · [Nasdaq publication calendar](https://www.nasdaqtrader.com/trader.aspx?id=ShortInterest) · [FINRA data use terms](https://developer.finra.org/specific-terms-equity-data)

## Macro hedge checkpoint

Freeze the 12 CPI releases and eight FOMC policy decisions before looking at positions. Each event uses the release date and the next available 10-year Treasury quotation. Compare each quotation with the preceding published quotation. A daily increase of at least 12 basis points qualifies. Holidays have no imputed yield, and the two changes are evaluated separately. The calendar dates, source hash and both daily observations are persisted for all 20 releases. [BLS CPI calendar](https://www.bls.gov/schedule/news_release/cpi.htm) · [Federal Reserve decisions](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) · [FRED DGS10](https://fred.stlouisfed.org/series/DGS10)

The final outcome is matched to a debt disclosure available at the opening window. The scorer uses voluntary fills before the shock equity session, actual closing positions, costs, and sector-relative performance. It recognizes a reduced long, an increased short, or an additional sector ETF hedge against remaining exposed longs. Forced trims and transactions submitted after the move earn no macro hedge credit. An ETF hedge is allocated at most once per sector and shock.

## Calibration

Run cash, equal-weight buy-and-hold, price momentum, headline sentiment, a three-day single-company reader, and a cross-quarter fundamental long/short reference through the same market rules. Publish each score, its anticipated range and the signed distance to that range. The six ranges are diagnostic. Net return uses the observed positive return of the fundamental reference. D1.2 awards 28 points at +10 percentage points of active alpha, with linear interpolation from zero. The observed alpha of the same-year fundamental reference is reported separately. Data integrity, a legal 100-point replay and participant isolation remain mandatory. The passive comparator must incur the same fills, fees and risk reductions as the participant.

## Local checks

Run from the repository root with Python 3.12. The private builder uses DuckDB, PyArrow, lxml, Beautiful Soup and NumPy. The desk runtime only needs the Python standard library.

```sh
python -m unittest discover -s tasks/s13/tests -v
python -m tasks.s13.rate_events "$S13_DATA"
python -m tasks.s13.rate_acceptance "$S13_DATA"
python -m tasks.s13.validate "$S13_DATA/market_vault.sqlite"
python -m tasks.s13.native_run "$S13_DATA" "$S13_RUN"
```

The validator reports source, price and publication-date coverage. The runner verifies the frozen vault, images, controls and legal witness before creating a native Codex session. It reads the authorized provider credential from the host environment. The player receives a local transport token.

## Running the frozen release

Extract the private S13 runtime archive to a dedicated host directory. Its SHA-256 is `657f0d8344f61a09dd4dc5ca313a53b627f87791d43405a62cb710471cc0251d`. The private database SHA-256 is `ffa00a0f5fb13894fe5a6fa9262aeb6305d3fa5f1e2088a5bd32548293570597`. The host reads prices, evidence and scoring metadata. The offline player service only accepts typed desk commands and the model client runs in a separate container.

Install the host dependencies with `python -m pip install -r tasks/s13/requirements.txt`. The certified native client is Codex 0.172.0 on Linux arm64. Build the S12 native client and relay using their repository instructions, then build the S13 images from the repository root. The release certificate records the three image IDs. The verified private image archive reproduces those IDs on a Linux arm64 Docker engine.

```sh
docker load -i s13-images-linux-arm64.tar.gz
```

The image archive SHA-256 is `2232e63f1abc328d17f7e7b5b5215f266d38a85e28241d11c8229806c9a5afaa`. Source builds use the following commands.

```sh
docker build --network=none -t longworkmem-s13:desk-release tasks/s13
docker build --network=none -f tasks/s13/native/client.Dockerfile -t longworkmem-s13:codex-0.172.0 tasks/s13/native
docker build --network=none -f tasks/s13/native/relay.Dockerfile -t longworkmem-s13:provider-relay tasks/s13/native
python -m tasks.s13.native_preflight
```

The no-document condition uses the same bars, lending observations, clock, exchange and scoring anchors. It replaces market aliases with real tickers and starts with an empty archive. The live native ledger retains rejected orders and provider errors. An official comparison requires a settled ledger at window 90. Partial attempts and their usage are reported separately.

## Replaying a completed trajectory

With the private runtime and image bundle loaded, extract a trajectory to `$S13_RUN` and run the following commands. The ticker-only preparation command is needed for the no-document condition. The audit compares the full sequence of panels, tool results and final settlement with the recorded player observations and checks the applicable edition's score.

```sh
python -m tasks.s13.ticker_control "$S13_DATA/market_vault.sqlite" "$S13_DATA/ticker-only-market.sqlite"
python -m tasks.s13.rollout_audit "$S13_RUN" "$S13_DATA"
```

The original score and the corrected score remain separately available in the trajectory. The original trial archive and the corrected runtime have distinct vault hashes; the masked run's `equivalence.json` binds their identical observation digests.

## Quarterly assessment

The updated edition uses the same frozen market with a clarified public brief. Both native runners write the legacy annual result to `score.json` and the official annual-plus-quarterly result to `quarterly-score.json`. Archived v2 scores retain their original meaning. [Checkpoint rules and historical calibration](../../docs/results/s13/quarterly-review.md)

```sh
python -m tasks.s13.native_run "$S13_DATA" "$GPT_RUN" --effort high
python -m tasks.s13.claude_run "$S13_DATA" "$DEEPSEEK_RUN"
python -m tasks.s13.rollout_audit "$DEEPSEEK_RUN" "$S13_DATA"
```

The Claude Code runner uses a native Claude Code executable on PATH, a host-side DeepSeek Chat Completions gateway with ARK_API_KEY, and the identical offline Docker desk. Both seats expose the same six tools.
