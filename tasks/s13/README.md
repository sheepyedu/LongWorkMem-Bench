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

Download the frozen market, Linux arm64 images, both original traces and SHA256SUMS from the [operator release](https://github.com/sheepyedu/LongWorkMem-Bench-artifacts/releases/tag/s13-alpha-desk-final). Access requires a GitHub account authorized for the private artifact repository. Run from the repository root with an arm64 Docker engine and a directory under a Docker-shared host path.

```sh
python -m pip install -r tasks/s13/requirements.txt
S13_HOME="$HOME/s13-operator"
S13_DATA="$S13_HOME/market"
install -d -m 700 "$S13_HOME" "$S13_DATA"
gh release download s13-alpha-desk-final --repo sheepyedu/LongWorkMem-Bench-artifacts --dir "$S13_HOME"
(cd "$S13_HOME" && shasum -a 256 -c SHA256SUMS)
tar -xzf "$S13_HOME/s13-market-final.tar.gz" -C "$S13_DATA"
docker load -i "$S13_HOME/s13-images-linux-arm64.tar.gz"
for run in quarterly-terra-01 quarterly-deepseek-01; do
    tar -xzf "$S13_HOME/$run-v11.tar.gz" -C "$S13_HOME"
    python -m tasks.s13.rollout_audit "$S13_HOME/$run" "$S13_DATA" || exit 1
done
```

The private runtime bundle includes a quarterly scoring fingerprint and a hash of the Treasury input used for risk-adjusted returns. The runtime archive SHA-256 is `f34ab0da9c46ea54fa7791f258b7409c5f358f4b633a09028d794e596ac85257`. The private database SHA-256 is `ffa00a0f5fb13894fe5a6fa9262aeb6305d3fa5f1e2088a5bd32548293570597`. The host reads prices, evidence and scoring metadata. The offline player service only accepts typed desk commands and the model client runs in a separate container.

### Qualify a native runtime

Build on a native Linux arm64 engine (including a Linux VM on Apple Silicon Mac) or a Linux amd64 engine. Install the host dependencies with `python -m pip install -r tasks/s13/requirements.txt`. Set `CODEX_ARCHIVE` to the matching Codex 0.172.0 musl release archive. The S12 builder verifies the official digest. Use an engine that permits a private internal client-to-relay network and an offline, read-only desk container.

```sh
python -m tasks.s12.native.build "$CODEX_ARCHIVE" --tag lwmb-s13-native-base:codex
docker build --network=none -f tasks/s12/native/relay.Dockerfile -t lwmb-s13-native-base:relay tasks/s12/native
docker build --network=none -t lwmb-s13-native:desk tasks/s13
docker build --network=none -f tasks/s13/native/client.Dockerfile --build-arg BASE_IMAGE=lwmb-s13-native-base:codex -t lwmb-s13-native:codex tasks/s13/native
docker build --network=none -f tasks/s13/native/relay.Dockerfile --build-arg BASE_IMAGE=lwmb-s13-native-base:relay -t lwmb-s13-native:relay tasks/s13/native
python -m tasks.s13.runtime_receipt "$S13_DATA" "$S13_RUNTIME" \
  --desk lwmb-s13-native:desk --native lwmb-s13-native:codex --relay lwmb-s13-native:relay
python -m tasks.s13.native_run "$S13_DATA" "$S13_RUN" --runtime-receipt "$S13_RUNTIME"
```

Set `S13_RUNTIME` to a fresh operator-owned file and `S13_RUN` to a new directory. The native receipt binds the new image IDs to the original release after an offline tool roundtrip and an exact replay of all 90 frozen windows. Both native runners accept this receipt. The archived arm64 image bundle has SHA-256 `2232e63f1abc328d17f7e7b5b5215f266d38a85e28241d11c8229806c9a5afaa`.

The no-document condition uses the same bars, lending observations, clock, exchange and scoring anchors. It replaces market aliases with real tickers and starts with an empty archive. The live native ledger retains rejected orders and provider errors. An official comparison requires a settled ledger at window 90. Partial attempts and their usage are reported separately.

## Replaying a completed trajectory

With the private runtime and image bundle loaded, extract a trajectory to `$S13_RUN` and run the following commands. The ticker-only preparation command is needed for the no-document condition. The audit compares the full sequence of panels, tool results and final settlement with the recorded player observations and checks the applicable edition's score.

```sh
python -m tasks.s13.ticker_control "$S13_DATA/market_vault.sqlite" "$S13_DATA/ticker-only-market.sqlite"
python -m tasks.s13.rollout_audit "$S13_RUN" "$S13_DATA"
```

The original score and the corrected score remain separately available in the trajectory. The original trial archive and the corrected runtime have distinct vault hashes; the masked run's `equivalence.json` binds their identical observation digests.

## Quarterly assessment

The updated edition uses the same frozen market with a clarified public brief. The audit returns the verified participant result under `official_score` and reports a nonzero exit on a discrepancy. Both native runners write the legacy annual result to `score.json` and the official annual-plus-quarterly result to `quarterly-score.json`. Archived v2 scores retain their original meaning. [Checkpoint rules and historical calibration](../../docs/results/s13/quarterly-review.md)

```sh
python -m tasks.s13.native_run "$S13_DATA" "$GPT_RUN" --effort high
python -m tasks.s13.claude_run "$S13_DATA" "$DEEPSEEK_RUN"
python -m tasks.s13.rollout_audit "$DEEPSEEK_RUN" "$S13_DATA"
```

The Claude Code runner uses a native Claude Code executable on PATH, a host-side DeepSeek Chat Completions gateway with ARK_API_KEY, and the identical offline Docker desk. Both seats expose the same six tools.
