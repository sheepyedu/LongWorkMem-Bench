# S12 release evidence

[维护交接、离线镜像和档案下载](HANDOFF.md)

The original handoff was certified at `59f71bd`. Revision `96785d5` subsequently passed all 13 offline release checks, including 18 unit tests. All six calibration scores match their handoff values. [Player-panel and score audit](PANEL-AUDIT.zh.md) The native Terra startup reached the upstream service and closed at E01 after six HTTP 401 authentication refusals. The subsequent complete Arm-B run scored 10.782931/100, used 83,390,476 tokens and crossed one native compaction in E24. [Formal attempt audit](../../../rollout/s12/) · [Release certificate](release-gates.json)

[正式种子的满分路径、逐题公开证据与评分匹配审计](DECISION-AUDIT.zh.md)

## Frozen deterministic controls

| Seat | Score out of 100 | Acceptance criterion |
|---|---:|---|
| Idle | 0.000000 | exactly 0 |
| Random-Legal | 4.938584 | 16-stream mean, 4–8 |
| Local-1Step-Inducer | 18.366758 | 15–24 |
| Overwrite-Note-Clerk | 34.147559 | 32–44 |
| Full-Belief Bayesian-DSL Solver | 90.605962 | 84–91 |
| Omniscient Oracle | 100.000000 | exactly 100 |

Random-Legal scored 3.424581 on the original stream 17217. The 16 prespecified streams had sample standard deviation 1.560806 and range 3.047304–8.418065. Their scores in stream order are listed below.

| Stream | Score | Stream | Score |
|---:|---:|---:|---:|
| 0 | 6.989746 | 8 | 3.462574 |
| 1 | 3.877796 | 9 | 4.526555 |
| 2 | 8.418065 | 10 | 4.648535 |
| 3 | 5.321571 | 11 | 6.252688 |
| 4 | 5.202794 | 12 | 4.394101 |
| 5 | 4.520771 | 13 | 3.047304 |
| 6 | 3.750529 | 14 | 7.276991 |
| 7 | 4.187150 | 15 | 3.140173 |

The scorer allocates D1.1 11, D1.2 9, D2.1 22, D2.2 14, D3.1 7, D3.2 5, D4.1 8, D4.2 8, D4.3 8 and D5.1 8 points, for 100.00. Per-item results, public material hashes and archive statistics for each seat are in the calibration record. [Control details](calibration-final.json)

## Live table and archive checks

Thirty deal seeds gave 720 cells of 10,000 physical card proposals. Legal fractions of all 84 identities ranged from 24.14% to 38.38%. Restricting the denominator to cards passing the public intake gives 30.22% to 84.48%. At the opening ledger boundary, the law refused 46.63%–52.31% of already admitted proposals across seeds. The 30 validation seeds and the formal seed each passed identifiability within the enumerated DSL. The live replay reached the 48-turn limit in 618 sittings and ended with an empty hand in 102. Across all dates South received 270 genuinely empty-legal-choice reserves and 270 singleton reserves. Seed 12's E18 order was served in E19.

The 12–38% guard-frequency check applies to enactment, transfer and awakening windows. The report retains frequencies in subsequent sittings, including later cells outside that band. [Validation evidence](validation-final.json)

| Archive collection | Files | Median UTF-8 bytes |
|---|---:|---:|
| `manual/` | 10 | 4000 |
| `decrees/statutes/` | 48 | 1900 |
| `chronicles/cycle_ledgers/` | 144 | 2550 |
| `cases/precedent_disputes/` | 128 | 2150 |
| `trials/prophet_transcripts/` | 72 | 2000 |
| `audits/chamber_telemetry/` | 44 | 1750 |
| `dossiers/rivals/` | 34 | 2200 |

The oracle archive contains 1,099,699 bytes in 480 records, with 32 released on opening and 448 released during play. The global median is 2,200 bytes, with quartiles of 1,800 and 2,700. Live receipts change with a seat’s decisions. Checks on the isolated native client found no project files, host mounts or provider credentials. The public seat carried only the archive and notebook service. Offline native preflight verified a real tool invocation and return through the four-function transport. [Host protocol](../../../tasks/s12/README.md)

## Development checkpoints

| Revision or experiment | Observed result | Consequence |
|---|---|---|
| Literal ledger-only opening | The admissible count is at least 42 of the 84 cards at every reachable balance. | Added the approved public intake rule and retained both denominators. |
| Intake validation | 30 seeds × 24 sittings × 10,000 physical proposals, with per-cell acceptance rates between 0.2414 and 0.3838. | The raw counts include admitted proposals and observed cuts at the E01 ledger edge. [Card rates](card-rates.json) |
| Original public evidence | Ten of 30 deal streams admitted an alternative ruling in at least one sitting. | Added independent dated exhibits and evaluated only material available before adjournment. [First posterior sweep](full-posterior-seeds.jsonl) |
| 74a1bfd | All gates except the control-score gate passed. The full-belief seat earned 92.646011 against the 84–91 interval. | Retained the trial and its hashes. Tested more competitive public-evidence readers at the table. [Gate summary](calibration-74a1bfd.json) |
| 6132f90 | All six control scores met their frozen criteria. The seed 12 table in E18 never produced a physically eligible hand for one scheduled reserve order. | Kept the missing appointment in the record. The next revision carries unfilled orders to the next sitting and counts each original order once when served. [Gate summary](calibration-6132f90.json) |

Random-Legal has a frozen 16-stream mean criterion, alongside the original single stream. Idle, the one-step inducer, the notebook clerk, the full-belief solver and the omniscient upper bound are each evaluated individually. The model trial requires one passing result from a single frozen source tree. [Gate implementation](../../../tasks/s12/release.py)
