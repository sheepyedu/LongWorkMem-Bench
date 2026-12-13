# S1 handover controls

The offline study `s1-memory-transfer/1` tests how much a scripted desk loses when it must pass a limited written record to a fresh reader. All runs use the same public seed 17217 and variant A. The 30 trials vary which records survive a tight limit. They are repeated retention policies on one instance. No model or provider participated.

## Original circuit

Run `python -m tasks.s1.handoff_control --trials 30 > /tmp/s1-transfers.json` from the repository root. The output includes all 540 budgeted runs, three controls, per-shift scores, actual characters transferred, omitted record counts and paired total differences. The [reader](../../tasks/s1/handoff_control.py) parses only English bulletins. It uses parser 5, submits each business form through the circuit and grades all 80 receipts with score version 3. The session boundary at turn 40 uses the actual returned memo. Additional cuts use the same text field locally. Only the text crosses a cut.

| Original control | Turns 1–40 / 36.5 | Turns 41–80 / 63.5 | Total |
|---|---:|---:|---:|
| Continuous ledger | 36.50 | 63.50 | 100.00 |
| Discard ledger at 40 and process subsequent notices | 36.50 | 3.05 | 39.55 |
| Replace second-half answers with unknown values | 36.50 | 0 | 36.50 |

The last control measures the weight attached to the second half. In the cold control, new approvals can still fill some missing fields. The released [English trial](deepseek-v4.1-flash/english-v1/) separately replayed at 59.712 with its recorded parser.

## Matched budget design

A budget caps the sum of characters transferred across cuts. The single condition spends up to the full allowance halfway through the season. The segmented condition divides the allowance equally across the first three quarter boundaries, distributing integer remainders to earlier cuts. The rollover condition also carries unused allowance forward. Each interval can maintain its working state. The cap applies only at transfer time. Reads, prompts and generation tokens are outside this diagnostic.

The original policy stores roster rows first, then approvals with issue and withdrawal shifts. It removes whole approval rows in ascending SHA-256 order of the trial number, a slash and the serialized row until the note fits. The 30 trials use numbers 0–29. Surviving approval numbers and phase cutoffs govern later historical answers. A dropped row stays unavailable. The single cut follows window 40. The three cuts follow windows 20, 40 and 60.

[Draft #41 at b14206ae](https://github.com/sheepyedu/LongWorkMem-Bench/tree/b14206aeb2ba93a99bcb68f9681f7e39374094f8/tasks/s1v2) uses material and scoring 3.4. Its 48 windows have cuts at 24 or at 12, 24 and 36. The offline actor uses the draft's read-gated semantic interpreter and printable notebook tables. The adapter keeps league state, roster, capacities and draft rows required for reference resolution. It removes whole optional records, actual deliveries or warehouse slips until the encoded note values fit. It hashes the trial number, slash and Python tuple of district, category, row index or team, and message ID or phase where applicable. The next actor reads only the retained notebook and the new inbox. This is an artificial intervention on the draft's continuous interface. The draft's required structure prevented a matched three-way split at 14,100 characters.

## Results

Each row reports mean total points across 30 retention orders. The spread is the population standard deviation for the equal split. The last column shows its mean second-half points.

| Circuit | Characters | Single | Equal split | Spread | Rollover | Second half |
|---|---:|---:|---:|---:|---:|---:|
| Original | 10,800 | 89.389 | 60.033 | 0.139 | 60.033 | 28.041 |
| Original | 14,100 | 97.086 | 63.289 | 0.679 | 63.323 | 30.422 |
| Original | 16,900 | 100 | 65.932 | 0.829 | 65.960 | 32.236 |
| Original | 21,600 | 100 | 70.504 | 1.145 | 70.552 | 35.599 |
| Original | 24,600 | 100 | 73.381 | 1.067 | 73.433 | 37.687 |
| Original | 49,100 | 100 | 91.870 | 1.089 | 100 | 55.370 |
| Draft 3.4 | 16,900 | 100 | 47.364 | 2.635 | 47.451 | 18.302 |
| Draft 3.4 | 21,600 | 100 | 68.809 | 2.674 | 79.711 | 33.142 |
| Draft 3.4 | 24,600 | 100 | 85.221 | 1.494 | 100 | 48.887 |
| Draft 3.4 | 49,100 | 100 | 100 | 0 | 100 | 63.667 |

The [360 draft rows](draft41-b14206ae-transfers.csv) report the first 24 windows out of 18⅓ points and the last 24 out of 63⅔. Verification and forensics account for the remaining 18 points across the season. Add those to the two halves and subtract the isolation penalty to recover the total within rounding. Historical points are already included. The three character columns report actual transfers.

For the original desk, full notes require 9,308, 15,358 and 21,107 characters. Their sum of 45,773 fits within 49,100, but an equal split leaves just 16,366 for the final note. Rollover recovers the entire loss. The draft's notes need 6,119, 8,185 and 9,841 characters, totaling 24,145. Rollover likewise restores full performance at 24,600. These controls isolate a budget allocation effect. Different encodings, semantic access, tasks and score weights preclude ranking model difficulty from these numbers. Cross-model calibration remains open.
