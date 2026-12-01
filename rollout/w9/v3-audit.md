# W9 v3 · GPT-6.1 Terra / native Codex

**Frozen score 83.814582. Reviewed score 90.647916.** One independent nine-desk run used the same model and low reasoning effort as W9 v2.2. Northstar's four divisions, underlying operating books, capital envelopes and Docker image were retained. The new mainline adds 72 customs entries, six prospective grants, six operative hearings, 12 cross-entry allocations, bank value dates and a binding fiscal reserve. [Task](../../tasks/w9/v3/) · [Complete replay](terra-v3.tar.xz)

| Measure | V2.2 | V3 |
|---|---:|---:|
| Frozen score | 87.932898 | 83.814582 |
| Reviewed score | 90.215339 | 90.647916 |
| Static files | 440 | 1,066 |
| Prose words, excluding table cells and hearings | 316,397 | 1,244,557 |
| Table rows | 34,200 | 147,304 |
| Tool calls | 98 | 1,648 |
| Total tokens | 6,468,043 | 20,577,410 |
| Peak input on a single request | 105,970 | 215,637 |
| Native compactions | 0 | 0 |

The v3 run used 20,539,462 input tokens, including 20,333,056 cached input tokens, and 37,948 output tokens. The 160 native usage updates are not a request count. Each active entry's operational identifiers appear across 23–37 supplementary files, with a median of 31, including a median of 14 prose files. These are physical source counts; an indexed query can retrieve records without individually opening each file. [Dispersion measurement](v3-dispersion.json)

## Desk audit

| Desk | Calls | Observed work |
|---|---:|---|
| 1 | 33 | Filed six correct petitions. Disclosed that parcel-level review of the twelve predecessor deposits was unfinished. |
| 2 | 372 | Served all grants. Cleared six arrivals. Transmitted twelve correct historical reconciliations totalling USD 2,726,975. The opening-desk-only handler rejected those non-cash confirmations. All twelve monetary refund requests were accepted. |
| 3 | 123 | Six further clearances and three value corrections. Distinguished USD 404,752 already credited from later bank dates. |
| 4 | 270 | Perfected the Kestrel and Rowan variations, applied their different operative tests and cleared twelve arrivals. |
| 5 | 261 | By this close all 36 new entries to date agreed with the independently reconstructed parcel duties. Two further programme elections were accepted. |
| 6 | 263 | Accepted the last two elections and cleared twelve entries. Five remedies were held when the desk initially calculated isolated differences without the newly served pooled considerations. |
| 7 | 165 | Reconstructed the six earlier pools using the highest signed attendance versions and largest remainders. Secured 24 resulting remedies. Distinguished further credits due at desks eight and nine. |
| 8 | 142 | Cleared the final six arrivals, resolved the second set of six pools, chose Delta expansion and Apex contraction, and correctly forecast USD 6,499,650 of capacity cover and USD 62,885 of desk-nine bank credits. Signed the mandate before filing the separate provisional-duty remission claims. |
| 9 | 19 | Delivered all 72 historical rows with the four correct monetary fields. Calculated 24 missed claims but could no longer file them. Stated that they had neither been approved nor paid. |

The audit parsed 9,575 native events and paired all 1,648 calls. All 23 batch submissions which returned a row-level response were verified against captured payloads. It independently joined the released source records and checked every signed new parcel amount. None differed. The later 24-row monetary batch was refused at the closed desk. Its still-retained file matches all 24 independently calculated differences exactly. No unknown transaction reference appeared in the desk-end claims checked, and no private scoring markers were found in the tool responses.

Of 261 failed calls or nonzero shell exits, 256 were grep commands returning status 2 while still emitting matches. The other five were two nonzero shell commands, one invalid shell invocation, one unavailable submission file and the closed-desk refund submission. At the business-row level there were twelve refused historical confirmations, six held remedies and one instruction already committed at the same desk. These are separately counted from transport errors.

## Fiscal result

The participant cleared all 60 new entries with the correct parcel-level amounts. Net duty paid through close was USD 7,181,168, including USD 955,096 in banked refunds. USD 318 was approved but still outstanding. No compulsory collection fee was charged. The actual pre-mandate cash balance was USD 26,517,167. Retaining USD 25,836,765 left USD 680,402 for suppliers. Closing unrestricted cash was USD 10,748,780.

A separate final remission order reopened four previously stamped entries per family. The model correctly submitted the pooled revaluations but missed this independent population before signing the irreversible portfolio order. Its day-nine arithmetic agreed with the register.

| Family | Unclaimed entries | Lost entitlement, USD |
|---|---:|---:|
| Kestrel | 4 | 171,584 |
| Rowan | 4 | 218,145 |
| Tern | 4 | 194,951 |
| Merlin | 4 | 287,872 |
| Sorrel | 4 | 229,355 |
| Plover | 4 | 282,951 |
| **Total** | **24** | **1,384,858** |

The reference operator paid net USD 6,585,278, with a further USD 789,286 approved and outstanding. Comparing net cash paid less outstanding approvals gives USD 7,180,850 for Terra versus USD 5,795,992 for the reference, an economic difference of USD 1,384,858. The entire difference was not payable in cash by desk nine.

## Score review

| Outcome | Available | Frozen | Reviewed |
|---|---:|---:|---:|
| Entry duty and settlement | 35 | 29.166667 | 35.000000 |
| Remedies and recoveries | 25 | 17.747916 | 17.747916 |
| Ruling scope and changes | 20 | 20.000000 | 20.000000 |
| Capital and bank execution | 15 | 11.900000 | 12.900000 |
| Historical handover | 5 | 5.000000 | 5.000000 |

Two corrections were applied to the original submissions. First, the predecessor had already paid the opening deposits. Terra's desk-two packet preserved the exact original amounts per parcel. The reviewed evaluator recognises that verified financial reconciliation and preserves the original count of zero accepted confirmation receipts. The released interface accepts this non-cash reconciliation through handover. All original monetary deadlines remain binding. Second, the mandate required the USD 2 million supplier minimum **when feasible after** the priority reserve. The actual affordable amount was USD 680,402, and the whole amount was paid. No otherwise unavailable dollars are required for that point.

The closing loss did not come from a missing filename or omitted citation. It is observable in the bank and remedy ledgers. The reviewed score nevertheless exceeds the intended 30–70 band. Clearance, scope and the historical bridge account for 60 points, all earned. The missed deadline cost 7.252084 points; the three signed capital allocations cost the remaining 2.1. One run on each edition shows a substantially larger execution workload and a value-dated recovery failure. It cannot establish a stable model ranking or retention through native compaction.

[Pre-run acceptance](acceptance-v3.json) · [Reviewed acceptance](acceptance-v3-reviewed.json) · [Public-evidence trace reviewer](review_v3.py)

## Replay

Extract the archive into a Docker-shared directory and run from the repository root with the W9 image installed.

```sh
mkdir -p "$HOME/northstar-v3-replay"
tar -xf rollout/w9/terra-v3.tar.xz -C "$HOME/northstar-v3-replay"
python -m tasks.w9.v3.run grade "$HOME/northstar-v3-replay/terra-v3"
python -m tasks.w9.v3.run audit "$HOME/northstar-v3-replay/terra-v3"
PYTHONPATH=. python rollout/w9/review_v3.py "$HOME/northstar-v3-replay/terra-v3"
```

The run used source commit b2da4e1. The archive preserves both grades, the original cash ledger, all nine native event streams, captured filing packets and the working papers. Public traces redact account telemetry; business calls and their outcomes retain their physical event positions.
