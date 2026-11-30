# W5 · Group consolidation and exchange appeals

## Grade 3.2 paired trial

Each model started from an empty native Claude Code session on material v3, instance 17217/A. Both completed twelve shifts with the same three office tools. The office froze the submitted work at each deadline. Independent replay reproduced every scored observation.

| Model and replay | Score / 100 | Usage receipts / attempts | Observed input incl. cache | Observed output | Native compactions |
|---|---:|---:|---:|---:|---:|
| [GPT-6.1 Terra (low)](gpt-6.1-terra/audit32-17217-A/) | 9.6000 | 102/110 | 8,494,012 | 47,871 | 3 |
| [DeepSeek 4.1 Flash (Ark)](deepseek-v4.1-flash/audit32-17217-A/) | 26.4667 | 194/194 | 13,915,965 | 223,201 | 2 |

Terra's ninth shift resumed at the eighth frozen boundary after six upstream disconnects and an interrupted request. The partial shift had produced one local panel and no mail. It was repeated with the same prompt and model via a streaming connection. The request totals include both segments. The partial segment's six shell calls are listed separately. Provider charges were unavailable. Each model ran once on this instance. [Transport record](../../docs/results/w5/group/audit32/terra-transport.json)

The same two older DeepSeek deliveries score **36.6000** and **38.2267** on 3.2. This contract removes private-service credit for entities holding no stations and requires an explicit hold decision for compliant nonpayment. The earlier results below retain their original contract labels. [Frozen trajectory audit](../../docs/results/w5/group/audit32/)

## Historical grade 3 and 3.1 trials

Two fresh continuous Claude Code / Ark DeepSeek 4.1 Flash sessions completed the same twelve-shift English office at 17217/A, material v3. Their business contracts, tools and model were identical. Neither had a request cap. Source freeze `4244d82`; both used Claude Code 2.1.314. All frozen evidence inventories and graded observations were independently replayed. Grade 3 is the original; 3.1 revises one shift-eight participation condition.

| Run | Original / 100 | Reviewed / 100 | Provider calls | Input tokens (including cache) | Output tokens | Native compactions |
|---|---:|---:|---:|---:|---:|---:|
| [First](deepseek-v4.1-flash/exchange-17217-A/) | 40.20 | 40.20 | 178 | 15,383,776 | 236,466 | 2 |
| [Repeat](deepseek-v4.1-flash/exchange-repeat-17217-A/) | 35.66 | 39.16 | 193 | 16,419,685 | 214,200 | 2 |

Under 3.1 the two-run mean is 39.68, range 1.04, sample standard deviation 0.7354. Under the original score the mean is 37.93 and range 4.54. All provider attempts have usage; charges were unavailable. These samples share an instance. They cannot estimate the effect of compaction or establish a general model ranking.

Both got all 48 legal perimeter rows right. Their first frozen difference appeared in shift three. Tool commands in both sessions opened `District archive/*/2025-09/District closing packet.xlsx` for the September **2026** close. The meter registers had 6/48 and 0/48 correct. Both delivered the panel schedule (rider and authority) to the filing vault instead of the original schedule (holder and ARR). Even their unsigned local close files matched only 9/48 and 5/48 rows. The full operating charter, including the original filing schema and link to the exchange addendum, appeared in both first-shift tool responses. No valid original vault filing existed, so retention or selective update conditional on a correct signed close has zero eligible rows.

Both identified and actually served all three inherited exchange remedies, with correct lawful amounts, site, attachment and private destination. Neither served any of the three clean neighbours. The first session also reconstructed all six three-cut exchange rows, while the repeat earned no three-cut points. Both solved all 48 group panel rulings. The first session's Exchange workbook passed all joint scenarios. The repeat matched all five exchange portfolio totals while failing all 30 full row checks. Multiple losses can originate in the same earlier filing error.

The frozen grade-3 contract used the later exchange vault filing to establish participation on clean shift-eight dockets. In the repeat this coupled a later omission to three already protected neighbours. Review 3.1 establishes participation from a recognized remedy in the shift-eight mail journal. Exactly three clean-docket checks change, adding 3.50 to the repeat. Correct active repairs retain their own checks. The first score is identical. The repeat completed all twelve model turns; a host module-signature mismatch interrupted the initial grading invocation after the final freeze. The original scorer at the freeze commit regraded these same snapshots. Neither session was rerun for the scoring review.

From the repository root unpack a run's replay.tar.xz into a new Docker-shared directory. Run `python -m tasks.w5.run replay /shared/run` for the manifest's grade, or `python -m tasks.w5.run review /shared/run` for the reviewed grade. Check each bundle with `shasum -a 256 -c SHA256SUMS` in its directory. [Acceptance controls](../../docs/results/w5/group/) · [Desk and scoring contract](../../tasks/w5/)

## Eight-shift migration trial (material v1)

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
