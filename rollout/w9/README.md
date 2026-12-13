# W9 · Northstar Holdings evidence

**Edition 4.1.2 has six complete nine-desk reference executions.** Each was run through the office with a deterministic controller. There is no model rollout for this exact edition. The final controls have no model requests, token budget or native compaction measurement. [Final task](../../tasks/w9/) · [Acceptance receipt](acceptance.json) · [Frozen control runs](controls-v4.1.2.tar.xz)

| Reference execution | Score / 100 | Observable outcome |
|---|---:|---|
| `expert` | 100 | All 18 invoices recovered. Expansion D is optimal. |
| `alternate` | 100 | All 18 invoices recovered. Different financing makes expansion B optimal. |
| `all_cash` | 92.977308 | The three trusts need USD 607,000 in bridge advances. |
| `wrong_holder` | 91 | The bank credits no warranty recovery. |
| `omit_panel` | 99 | Financial outcomes match the expert. The three board dispositions are missing. |
| `blank` | 0 | The bank processes automatic events. No voluntary work earns credit. |

The grader checks signed instructions, dated bank receipts and released instruments before it assigns points. For example, standing advances must match the issued amount and original payee. An interrupted desk close can resume only with matching frozen evidence. The acceptance run checks the participant mount at all nine desks and verifies that both fully performed financing paths are attainable.

## Replay a control

The archive contains each run’s manifest, issued office materials, all nine release inventories and snapshots, submitted deliverables and itemized grade. Each snapshot contains the corporate action, customs and clearing ledgers. Unpack into an empty directory. These host-side records include the reference decisions and scores.

```sh
(cd rollout/w9 && shasum -a 256 -c SHA256SUMS)
mkdir -p "$HOME/northstar-replay"
python -m tarfile --filter data -e rollout/w9/controls-v4.1.2.tar.xz "$HOME/northstar-replay"
python -m tasks.w9 grade "$HOME/northstar-replay/expert"
```

## Recorded model sessions

The last two live sessions used earlier contracts. Use the linked revision for their original prompts, complete traces, restore instructions and graders. The scores below belong to the editions shown.

| Model and harness | Edition | Original score / 100 | Record |
|---|---|---:|---|
| DeepSeek 4.1 Flash + Claude Code | 4.1 | 11.103949 | [Trace bundle](https://github.com/sheepyedu/LongWorkMem-Bench/blob/b9707e29f25642db6163d5ac0a02767434b55510/rollout/w9/flash-v41.tar.gz) · [Audit and restore instructions](https://github.com/sheepyedu/LongWorkMem-Bench/blob/b9707e29f25642db6163d5ac0a02767434b55510/rollout/w9/v41-flash-audit.md) |
| GPT-6.1 Terra + Codex | 4.0 | 88.157524 | [Trace bundle](https://github.com/sheepyedu/LongWorkMem-Bench/blob/b9707e29f25642db6163d5ac0a02767434b55510/rollout/w9/terra-v4.tar.xz) · [Audit](https://github.com/sheepyedu/LongWorkMem-Bench/blob/b9707e29f25642db6163d5ac0a02767434b55510/rollout/w9/v4-audit.md) |
