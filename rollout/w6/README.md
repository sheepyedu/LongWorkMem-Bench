# W6 · US industrial close

All twelve participant prompts, work orders and synthetic business materials are in English. The original English IRS depreciation guides retain their multilingual assistance links. The current fixed instance is 17217/A, material v1.3 and score/3. Both trials below completed one continuous session. The last column replays the same frozen actions with the current office. Neither model played a fresh v1.3 trial.

| Participant | Played edition | Original score | Score/3 replay | Windows delivered on time |
|---|---|---:|---:|---:|
| Claude Code · DeepSeek 4.1 Flash | v1, score/1 | 76 | 76 | 9/12 |
| Codex · GPT-6.1 Terra, low effort | v1.1, score/1 | 67.396227 | 68.896227 | 12/12 |

DeepSeek delivered two otherwise correct schedules one window late and missed the shareholder handover. Terra used one rack conversion across projects, carrying an incorrect asset basis into tax. Its corrected score includes the Illinois certificate alias and the accurate historical EPS quotation. The publication reference was still incorrect.

| Public evidence | DeepSeek | Terra |
|---|---|---|
| Usage, per-window grades and hashes | [Summary](../../docs/results/w6/run-summary.json) | [Summary](../../docs/results/w6/codex-terra/run-summary.json) |
| Chronological event index | [482 events](../../docs/results/w6/events.csv) | [3,044 events](../../docs/results/w6/codex-terra/events.csv) |
| Frozen schedules and messages | [Replay bundle](../../docs/results/w6/frozen-filings.zip) | [Replay bundle](../../docs/results/w6/codex-terra/frozen-filings.zip) |
| Integrity checks | [SHA256SUMS](../../docs/results/w6/SHA256SUMS) | [SHA256SUMS](../../docs/results/w6/codex-terra/SHA256SUMS) |

Run from the repository root with a fresh output directory for each invocation.

```sh
python -m tasks.w6.restore runs/deepseek-original --trial deepseek
python -m tasks.w6.restore runs/terra-original --trial terra
python -m tasks.w6.restore runs/deepseek-current --trial deepseek --current
python -m tasks.w6.restore runs/terra-current --trial terra --current
```

The replay verifies the frozen office and reconstructs bank advices from delivered cashier instructions. The current-edition evaluation reuses the dated submissions and actual recipients. Full private traces are held on the experiment machine under `rollout/w6/claude-deepseek-4.1-flash/17217-A-v1/` and `rollout/w6/codex-gpt-6.1-terra/17217-A-v1.1-03/`. Two incomplete Terra attempts have no frozen window or score.

[Task and scorer](../../tasks/w6/) · [DeepSeek audit and upstream request index](../../docs/results/w6/)
