# S11 · Seventh Dawn — Vested Liens

**Archived release.** The final task is edition 5, public interface revision 2, with seed `711031` and Docker image `longworkmem-grayhaven:5.1`. [Task and Docker environment](../../tasks/s11/) · [Chinese audit](AUDIT.zh.md)

The archive contains one formal model trajectory. **DeepSeek 4.1 Flash scored 7/100** in one continuous Claude Code session over 85 windows. It played edition 5 on public interface revision 1. Replaying its recorded actions on the final interface reproduced every window’s closing state and all 276 score components. This comparison uses the original model decisions. [Result and interface replay](result.json)

| Component | Award | Recorded outcome |
|---|---:|---|
| Reservations | 0.5/42 | 1 qualified reservation from 66 attempts across 84 filings |
| Main handovers | 0.25/21 | 1 signed receipt |
| Adverse-interest protections | 0.25/21 | 1 registered protection |
| Historical opinions | 6/16 | 7 of 24 fields correct |

The run produced 188 game tool calls and 6 native compactions. The 255 successful provider responses accounted for 9,080,902 tokens. A further 240 gateway attempts ended with a closed SSH connection and have no confirmed usage. [Window ledger](window-review.tsv) · [Case receipts](receipt-ledger.tsv)

## Replay

From the repository root, run the following commands with Python 3.12 or newer. Replay runs locally without a model API. The outer manifest checks the archived files and the inner manifest checks the extracted public dialogue and receipts.

```sh
(cd rollout/s11 && shasum -a 256 -c SHA256SUMS)
dest=$(mktemp -d)
tar -xzf rollout/s11/flash-cc.tar.gz -C "$dest"
(cd "$dest/flash-cc-01" && shasum -a 256 -c SHA256SUMS)
python3 -m tasks.s11.replay "$dest/flash-cc-01"
```

The public bundle includes every prompt, player reply, game call and return, plus the per-window audit, per-component proof and native evidence hashes. The full native session and provider request logs are retained in the experiment workspace under `rollout/s11/v5/flash-cc-01/`. [Download the public trajectory](flash-cc.tar.gz)

## Validation

A public-input reference completed the final task with 100/100 on the official instance and on 29 additional calibration seeds. Withdrawing each of the 17 title-dependent liens individually changed an awarded result along the full-score path. The released calibration and per-row evidence support inspection without another model run. [Final calibration](calibration.json) · [Source sensitivity](source-sensitivity.json) · [Per-row results](source-rows.json.gz)
