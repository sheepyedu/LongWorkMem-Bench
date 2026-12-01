# W9 v4.1.2 · task and scoring integrity review

The review covered the nine released desks, the ordinary customs ledger, FC clearing, three operating trusts, retained-invoice claims, capital decisions and the two handovers. The six group weights remain 15/20/30/20/10/5. V4.1.2 explicitly versions the revised score contract. The original v4.1 Flash and v4.0 Terra trials keep their own instruments and grades.

| Finding | Correction and observable check |
|---|---|
| Refunds and setoffs could exceed the beneficiary's economic exposure | A voluntary refund must be supported by cleared excess at that payee under the current cut. Pending excess has cancellation priority. Eligible notes apply only to the remaining unpaid obligation. A correctly addressed excessive monetary claim is recorded on hold, with no cash or score for the held amount. Duplicate references replay the receipt. Genuine partial draws and corrections at the next open desk are supported. |
| A timely application alone extended the ordinary predecessor remedy window | A protected opening now needs both timely filing and actual service by desk four. The separately published desk-eight reopening still applies to its designated entries. The regression distinguishes timely, late and absent service. |
| Some capital points did not require the work described in the task | The three mandatory panel dispositions share one of the ten capital points; two points remain for the executed portfolio choice. Each paper is checked against the signed position at desk seven. Correctly naming a paper in a handover earns no disposition points. The three dispositions are scored by decision; writing style and citation counts have no numerical weight. |
| Default supplier cash and an inherited deposit could earn execution credit | Each trust's 0.5-point timely-cash measure now credits the fraction of its avoidable shortfall actually covered through a funding choice. Default timely cash is computed from the opening trust, both facility calls and the senior draft. For an inherited customs entry the settlement atom requires the signed total to match the actual opening deposit; parcel accuracy remains separately scored. |
| Ambiguous or inexact JSON values could be interpreted as valid whole dollars | The money reader preserves decimal precision. Conflicting repeated fields invalidate the affected handover field or signed instruction. Other records retain their independent credit. A separately re-presented identical monetary instruction can retrieve the original receipt after the cut without reopening the book. |
| Some integrity checks operated only on the terminal state | Every release inventory and the nine dated, append-only ledgers are checked. Corporate cash ties each desk to customs and FC receipts. Signed monetary amounts and their debit, credit, fee or noncash effects must agree. Placement principal, premium, release date and available surety headroom are independently checked against the published undertakings. Each surety credit needs one corresponding dated original notice. The grader checks atom identities, numerical bounds and group totals. The scoring edition must match the public rider. Inconsistent custody raises a technical error. |
| The previously documented Flash restore command depended on a retired W8 file | W9 now owns its [pinned public archive restorer](restore_flash.py). A clean restore reproduced both the score and the native event audit. |

## Offline and historical evidence

| Policy | Score / 100 | Expected distinguishing outcome |
|---|---:|---|
| Fully performed, financing path D | 100 | 18 invoices recovered in full, no bridge advance |
| Fully performed, financing path B | 100 | Same recoveries, different best expansion |
| All six facilities in cash | 92.977308 | USD 607,000 bridge, zero incremental timely-cash credit |
| Correct funding, wrong warranty agent | 91 | No warranty recovery |
| Correct financial execution, omit all three panel dispositions | 99 | Identical financial outcomes to the first policy |
| Empty desk | 0 | No voluntary completion |

The regression suite passed 56 tests. Acceptance uses the current public operations and Docker image. At each desk it checks the hashes of the released materials, the participant's permitted writable directories, the read-only root and office, loopback-only networking, dropped effective capabilities, no-new-privileges, and absence of the checked service credentials and container-control sockets. The author-side grade, ledger database and future releases stay outside the participant mount. A separate scan found no tested private grading markers in 1,117 released files (including the internal XML of 96 workbooks) or the 15 public tool schemas. [Machine-readable acceptance](acceptance-v412.json)

Restoring the existing Flash archive reproduced **11.103949**, all **1,625 historical atoms**, **462 provider requests**, **972 business tool calls**, and **2,225 native events**. The independent transcript audit matched the archived report, including zero differences between the recorded tool results and the host journal. The original Terra v4 archive also reproduced **88.157524** and all **1,604 atoms**. These are historical replays. No new model trial was run for v4.1.2.

These checks support ordinary participant isolation and the tested financial invariants. The host, Docker daemon, source checkout and acceptance receipt are trusted inputs. Possession of the public answers outside the blind office, deliberate resource exhaustion and a malicious host are outside the assurance provided by this review. Held instructions and ordinary business receipts still give operational feedback; the score does not identify the reasoning process that produced a valid decision.
