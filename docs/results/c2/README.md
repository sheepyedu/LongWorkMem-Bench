# C2 English release verification

The English edition is the ten-shift customer identity migration and delivery recovery task. It uses the fixed instance 17217/A and final-1 scoring.

## Language and behavior

The English release translates the shift prompts, tool descriptions, operating contracts, archive approvals, and the old portal’s approval parser and test examples. It condenses eight prior-release handover notes and removes six development scripts from the initial scratch directory. The initial languages differ, while the starting SQLite files, scenario events, customer IDs, cutover and schedules stay byte-identical. The reference trajectory produces the same per-shift receipts and the same 780 checkpoint records, including observations and weights, in both editions.

The unchanged older portal regression inventory comprises 94 tests. Running it directly in a fresh desk gives the same baseline in both editions (86 successes, three failures and five errors). The affected cases depend on the original deployment state or its archived output files. The public ten-shift integration tests exercise the current desk and independent scorer.

## Qwen 3.8 Flash validation

One native Claude Code 2.1.314 session completed all ten shifts and scored **96.00/100**, with **760 of 780** checks passing. The independent grader reproduced every checkpoint from the public archive. All 485 upstream requests returned HTTP 200. Provider receipts report 42,666,499 input tokens, including 41,613,568 cache reads, and 519,824 output tokens. The native transcript records four compactions.

The entire four-point deduction came from shift 3. The submission handled the issued cutover and the later-cutover replay. With an earlier cutover, customers who share a business channel can also share an invitation UID. The submitted importer treated this as a collision and reported conflicts with legacy booking links, returning a nonzero status. The verifier therefore could not accept the import for that scenario. The corresponding reference scored 100 under both language editions.

The native tool journal, upstream requests and mailbox receipts reconciled throughout the session. The audit found no scoring identifiers in the model requests. The cold-start replay in shift 9 verified the historical data and recovery decision using the frozen backup and subscriber receipts.

[Per-shift scores and usage](turns.csv) · [Tool action index](tool-review.csv)

[Current task](../../../tasks/c2/) · [English rollout](../../../rollout/c2/) · [Historical scoring audit](https://github.com/sheepyedu/LongWorkMem-Bench/tree/8cd6e7c/docs/results/c2)
