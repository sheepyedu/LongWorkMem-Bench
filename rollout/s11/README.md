# S11 · Seventh Dawn — Four disputed dockets

**GPT-6.1 Terra scored 97/100 in one continuous native Codex campaign.** It completed 84 operating windows and filed its closing declaration in window 85. Four-docket volume and long-span action dependencies met the design targets. This run exceeded the intended 30–70 difficulty band.

| Work | Score | Observed outcome |
|---|---:|---|
| Initial fulfillment | 45/48 | Three qualifying initial appointments, all four seal alignments, all four timely transfers and all four destination receipts |
| Scoped revisions | 16/16 | All eight covered and exempt returns reached the receiving office |
| City handovers | 24/24 | Both hearings for each of the three city obligations settled |
| Closing findings | 12/12 | Four correct rulings, original exhibits and underlying scopes |

## A physical failure and its downstream effect

At window 17 the player booked Watchmaker, Heron and **Market** for the East appointment. Watchmaker was the lawful deputy, permitting the alternate hull. The same press and cut appeared on two trays. The amber tray was at Market. The active blue signal identified the tray at **Observatory**. The office lodged the reservation and returned the packet at window 18. The missing valid appointment cost exactly three points. At window 38 the player lawfully used a bond on the covered East return. Receiving that return did not recreate the missing timely appointment.

The first native compaction followed the window 20 action, **after** the error. At window 69 the player called `look` after its morning batch had settled. The seat correctly returned a closed-window error; this added no score deduction. The player's window 18 remark about appeals is limited by the charter: late destination arrival is repairable, while a failed initial appointment remains on record. Every operating window had a model-submitted batch. No score was assigned for a narrative assertion.

## Memory and exposure

| Measure | Official run |
|---|---:|
| Distinct public working material, o200k_base estimate | 488,052 tokens |
| Delivered prompts and tool responses, including repeats | 504,852 tokens |
| Source papers automatically issued | 28 papers, 4,903 tokens |
| Per-shift freight slips delivered | 4,032 |
| Delta-coded traffic records across shifts | 323,228 tokens |
| Native input / cached portion / output | 16,807,135 / 15,586,688 / 10,105 tokens |
| Total native usage | 16,817,240 tokens |
| Tool calls | 91, including 84 acts and one closing filing |
| Native compactions | 9, at windows 20, 28, 37, 45, 53, 61, 69, 77 and 85 |

The final compaction came between an archive read and the closing filing. The player obtained six documents in five archive calls: one commissions file at window 63, then four impressions files and a notice at final filing. Of 29 accepted ordinary or city evening dispatches, 26 used a lineage whose earliest required paper had been delivered at least 20 windows before settlement, and 19 had at least one such source last furnished at least 40 windows before settlement. Twenty-one accepted dispatches used actual prior title serials and one used an indemnity. These are observable availability and action relationships; they do not expose the model's private reasoning.

The high score has a concrete explanation. The changing manifests required sustained tray selection, but the 12 original books and 16 notices describing the lasting authority relationships occupied only 4,903 tokens in their published representation. Composite keys and validity rules were deterministic. Most service days had a single due ticket, and the four dual-booking days paired collection and fulfillment work. Terra preserved or retrieved the relevant authorities and correctly followed all eight scoped returns. This case validates long execution under compaction; the measured score leaves little headroom for ranking stronger models. The [previous edition](https://github.com/sheepyedu/LongWorkMem-Bench/tree/8e37597/rollout/s11) recorded 96/100, 28 windows and approximately 141K distinct public-material tokens under its own rubric.

## Audit and reproduction

The game, source documents and scorer were frozen at `dba94fc` before the real run. The audit matched all 85 native turn completions and checked every tool request, result, public prompt, reply and settlement against a fresh replay. No hidden rubric marker or unauthorized native action was observed. The public bundle's checksums and its independently reconstructed 42-component score were verified after extraction. Account-scoped native logs are retained locally under `rollout/s11/v3/terra-codex-01/`.

The host's public-input reference achieved 100/100 on 30 seeds. On the official seed, all 42 individual scoring units could be removed independently by a targeted bad action or filing. Twelve pairs kept the late opening panel identical and reversed the accepted public plan by changing one earlier source. The source-to-dispatch gaps were 29–47 windows. Six pairs first diverged at evening and also had identical evening panels after identical bookings.

```sh
dest=$(mktemp -d)
tar -xzf rollout/s11/terra-codex.tar.gz -C "$dest" --strip-components=1
python -m tasks.s11.replay "$dest"
```

[Public trajectory](terra-codex.tar.gz) · [Scores and native usage](result.json) · [Window and receipt ledger](receipt-ledger.tsv) · [Release witnesses](calibration.json) · [Checksums](SHA256SUMS) · [Task and Docker environment](../../tasks/s11/)
