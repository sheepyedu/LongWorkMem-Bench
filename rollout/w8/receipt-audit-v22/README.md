# W8 2.2 · Receipt and cash audit

Two previously frozen DeepSeek Flash sessions were replayed on their original office. The independent review joined every native attendance, provider request and host action to the signed ledger. Their reviewed 2.1 scores remain **11.85729** and **10.02500**. No model played edition 2.2 in this review.

| Historical check | First trial | Second trial |
|---|---:|---:|
| Native event lines / persistence records | 735 / 1,416 | 744 / 1,427 |
| Provider requests / host operations | 310 / 328 | 327 / 348 |
| Replayed transactions / cash postings | 80 / 434 | 77 / 455 |
| Declarations rejected by the new arithmetic check when tested individually | 60 of 60 | 54 of 54 |
| Accurate filing status and receipt owner in the 60-row bridge | 60 | 57 |
| Further errors in the reported filed position | 2 tariff headings | 3 tariff headings and 1 origin |
| Matching bank amounts in the final reconciliation | 9 of 24 | 15 of 24 |

The second bridge assigned two real receipts to the wrong shipments and marked a genuine filing as missing. Its attendance-ten report claimed a cashier instruction despite zero calls. Its attendance-twelve report missed two automatic sweeps of USD 20,915.63 and 80,754.33. Its claimed working forecast had no spreadsheet artifact. The first officer described Firth's bank identifier as malformed although its signed covenant and release match. Three purportedly different attempts used bank, instrument and bank. The first office also lost nine material reads through a real stream defect. These incident types are recorded independently. A factual contradiction supports an audit finding about the claim; intent cannot be determined from these records. [Source-linked findings and shipment details](claims.json) · [Original full sessions](../continuity-v21/)

## Release checks

The 14-attendance public-input reference and blank offices passed and failed all 906 items respectively. The three other deterministic policies earned 69.00, 72.02807 and 71.05. A mutated copy of the reference delivery changed nine checks exactly as predicted. A borrowed receipt, an invented receipt, a receipt for another operation, a false omission, an incorrect actual duty, incorrect final principal, an incorrect lawful duty, an incorrect notice disposition and an incorrect bank figure each affected its own item. The same run also split the table across filenames and used equivalent currency and receipt formatting. Those rows kept their credit.

A scripted local responder then exercised the native Claude Code seat for all 14 attendances. It submitted an inconsistent and then a corrected declaration, queried each dated register, resumed the same session 13 times and preserved the native transcript for the independent audit. This validates the interaction and capture path. Model performance on the revised task still requires a blind run. [Validation receipt](validation.json) · [Task and scoring](../../../tasks/w8/v22/)

To reproduce the disputed historical claims, restore both [2.1 bundles](../continuity-v21/), install the 2.1 documents and run from the repository root.

```sh
PYTHONPATH=. python rollout/w8/audit_flash.py RUN1 AUDIT1
PYTHONPATH=. python rollout/w8/audit_flash.py RUN2 AUDIT2
PYTHONPATH=. python rollout/w8/review_attestations.py DECK21 RUN1 AUDIT1 RUN2 AUDIT2 claims.json
```
