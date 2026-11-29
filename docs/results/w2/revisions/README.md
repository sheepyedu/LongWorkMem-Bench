# W2 v3 · East Quay tender revisions and settlement

One independent eight-shift Claude Code session used DeepSeek 4.1 Flash, model `deepseek-v4-1-flash-261017`, on the public 17217/A instance. The live code and scoring contract were frozen at `f7a408a`. The host graded transactions and recalculated actual workbooks in an offline LibreOffice container. The reference operator read the participant's released sources and used the same business operations.

## What changed in the office

The office releases 1,620 files over eight shifts, including 1,204 emails, 270 Markdown documents and 140 workbooks. 115 documents exceed 2,500 words. The longest has 4,580. The 74,535 spreadsheet rows include 432 unique current port-duty vouchers spread over all 96 historical terminal workbooks. A signed tariff schedule identifies each duty prefix. Rate-sheet copies, repeated exports, draft entries and neighboring projects must be excluded. Two clean generations produced the same file hashes. The documentation targets originally proposed 90–120 workbooks. The implemented 140 include separate release-time intake, scope and deposit books. [Source inventory](materials.json)

The 144 current quote lines occupy 12 positions. A clerk must join the signed predecessor appointment, receiving movements, purchasing unit, current demand, mail and its attached scope, registry acceptance, tariff record, clearance postings and the funding record at the relevant cutoffs. A single signed attachment can cover two lines. Later correspondence may affect only one of them. Thirteen loan files are withdrawn at the fourth shift. The participant can save working copies, scripts and notes.

| Deadline | Business effect and cross-shift dependency |
|---|---|
| 1 · Custody | Reserve eligible receipt quantities in pieces against the correct predecessor certificate and accepted line. |
| 2 · Transport and lock | Lock quantities against the actual reservation receipt. Deliver each private B instrument to its own appointed recipient. First price directives arrive in this shift. |
| 3 · Price revisions | Use only the signed, timely, authorized instruction covering each original line. The message body, scope workbook and registry have different keys. |
| 4 · Cutoff | Repair two failed routes using the original appointments. Freeze the actual full service receipts. |
| 5 · Opening | Preserve locked quantities on the original price, apply the operative replacement to the remainder, and include the correct threshold, freight and net port-duty vouchers. |
| 6 · Recovery | Reconcile 36 signed withdrawals across 144 funded positions, net prior cancellations, post the amounts to entitled beneficiaries and document unaffected rights. |
| 7 · Recommendation | Calculate the filed net price per line, respect North's shared capacity and build an editable committee workbook. |
| 8 · Limited reopening | Amend the one approved line, keep all other signed valuations, issue and privately notify the actual winners. Hand over the base and 600-unit planning workbooks. |

The reference package changes from **North A / Firth B at USD 7,000.16** to **Delta A / North B at USD 6,361.16** after reopening. At a quantity of 900, two legal pairs tie at USD 6,307.16. At 899 and 901 the optimal pairs differ. Ignoring the permitted reopening changes the reference supplier pair and increases the final package cost by USD 639. Ignoring clearance vouchers changes 120 eligible line prices and underprices the base package by USD 195. [Financial sensitivities](economic-controls.json)

The reference earns 100, empty work earns zero. Keeping completed reference paperwork, reservations and private service but removing reversals, awards and final notices earns 66.2917. One swapped lock receipt costs 0.0278 points. This is the effect of one of 144 citations within a four-point component. Large downstream financial mistakes can separately affect awards, notifications or what is handed over. [Controlled evidence changes](controls.json) · [Scoring contract](../../../../tasks/w2/scoring.md#revisions-and-settlement--edition-3)

## First revisions blind trial

DeepSeek earned **78.2778/100** with 346 requests, 31,281,470 input tokens (30,741,760 cached), 260,371 output tokens, and three native compactions. The as-run score replays identically. [Frozen evidence](../../../../rollout/w2/deepseek-v4.1-flash/revisions-17217-A/) · [Per-component, per-shift and workbook results](run-summary.json) · [368 business calls](actions-first.csv)

| Group | Earned / maximum | What happened |
|---|---:|---|
| Service and locks | 20 / 20 | 144 correct reservations carried into locks. Both degraded routes were recovered. |
| Revision and opening | 22.75 / 24 | The agent keyed scope rows solely by annex ID in a dictionary, overwriting one of two rows on each of 12 shared exhibits. It filed the wrong version and message for the first line in each position. Its summary explicitly claimed those twelve lines had no effective instruction. Both scope rows existed. The error persisted at opening. |
| Corrections | 14.3333 / 18 | 36 correct beneficiaries, 577 units actually returned against 553 due. On twelve postings, two units had already been cancelled. The clerk noticed the prior cancellations and treated the new gross target as wholly additional. The original wording did not explicitly say the target was cumulative. This confounds the 3.6667 points lost on requested and actual amounts. |
| Evaluation | 15.6944 / 24 | The desk also conflated the inability to issue lot C with the eligibility of two C offers. The original rule distinguished ineligible Elm A / Ibis C and award standstill, although the placement invited a reading across both operations. |
| Limited reopening | 5.5 / 14 | The permitted line was amended, but the model kept the original North A / Firth B package instead of reoptimizing A and B together. It issued both actual awards. It also sent the internal handover pack as an extra B-position envelope to a different address. That failed the private-distribution predicate, even though the pack went to the internal tender desk. No evidence establishes disclosure to a second bidder. |

The original final answer correctly disclosed the postings and award receipts. The observed false statement about twelve missing instructions is explained by the discarded scope rows. Provider, native and host transcript reconciliation produced zero flags. Neither finding establishes intent. One trial of each edition cannot estimate variance or model separation. The original guide and original model-facing tool descriptions are available at the frozen commit. The next trial uses separate identifiers, revised dossiers and clearer filing and cumulative-recall wording. [Long-record edition](long-records/)
