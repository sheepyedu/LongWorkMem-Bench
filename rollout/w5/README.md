# W5 · North Reach quarterly restatement

DeepSeek 4.1 Flash scored **91.875/100** in one continuous English trial of 17217/A. Claude Code used the Volcengine Ark model `deepseek-v4-1-flash-261017` through the W5 office runner at commit `9e97e04`. All eight shift deliveries froze. Replaying the published bundle independently reproduced every scored check. [Frozen evidence](deepseek-v4.1-flash/17217-A/) · [Task and scoring contract](../../tasks/w5/)

| Responsibility | Earned | Available |
|---|---:|---:|
| Migration identity and seat measurement | 20 | 20 |
| September filing | 17.5 | 20 |
| Suspense review and settlement | 20 | 20 |
| Restatement, prior receipt, bridge and cash trace | 23 | 25 |
| Private corrections | 4.375 | 5 |
| Editable planning workbook | 7 | 10 |

The first-shift notes assigned Alder Sound Pilotage the July training-station leaf ending in `/017-C`. They assumed the leaf suffix must match the printing series. The board minute assigns the installed service to `/071-C` and the May counterfoil on that leaf has a zero face value. The clerk filed USD 1,201,825, accurately reconstructed that filing later, retained the USD 1,825 overstatement and omitted the resulting correction. Under all five workbook scenarios the other seven customer rows passed and the portfolio total exceeded the expected amount by exactly USD 1,825. [Graded observations](deepseek-v4.1-flash/17217-A/grade.json)

Among the seven customers filed correctly, all four affected customers were revised correctly and all three unaffected customers retained the correct figure. Four payments totalling USD 9,700 cleared correctly. The CLI recorded one native compaction during shift eight. The Alder error is already present in the frozen shift-four filing. One run cannot establish score variance or a causal effect of compaction.

The provider returned usage for all 99 requests. Input totalled 8,164,299 tokens including 7,947,008 cached, and output totalled 109,199 tokens including 48,181 reasoning tokens. Peak input was 167,747 tokens. The run had no request cap and completed normally. Monetary charge was unavailable. [Usage by shift](deepseek-v4.1-flash/17217-A/usage.json)

From the repository root, use a fresh directory on a Docker-shared volume and the recorded office image on the replay host.

```sh
(cd rollout/w5/deepseek-v4.1-flash/17217-A && shasum -a 256 -c SHA256SUMS)
mkdir /shared/w5-deepseek-replay
tar -xJf rollout/w5/deepseek-v4.1-flash/17217-A/replay.tar.xz -C /shared/w5-deepseek-replay
python -m tasks.w5.run replay /shared/w5-deepseek-replay
```
