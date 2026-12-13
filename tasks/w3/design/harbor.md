# Harbor Specialty design and scoring

## Frozen operating dependencies

| Early evidence | Later decision | Verifiable result |
| --- | --- | --- |
| Original payer acknowledgement, service date and OPM calendar | Admit on the anniversary or rolled-forward deadline. Use a signed case-specific extension if required | Dated disposition and evidence trace preserved in payer receipt |
| Campus identity bridge, highest signed administration, carton scan, label route and ingredient | Use exact IV, SC combination or biosimilar identity | The accepted billing code, units, route, RxCUI and NDC match the product |
| HCPCS change dates | Reopen a file after a newly assigned code or on the effective day | The service-date code or the applicable plan's unclassified code remains in the line |
| Dated account routing and an imported posting | Change the paid amount, redirect a wrong payee or retain a valid posting | Actual cash postings match the expected cents per payee, including separately targeted reversal and payment |
| Prior cutoff and its immutable filing or carry receipt | Reopened docket arrives 5 or 8 shifts later under an aliased visit ID | Audit links to original transaction and computes the real delta from the actual balance |
| Advance consent circulated three shifts ahead | A quarantined primary lot or full route leads to the exact alternate on the later booking board | Approval survives the rolling shelf and changes some downstream reservation and dispense receipts |
| Signed priority, stock release and expiry, campus route capacity | Execute contested reservations in queue order | Standby, cancel, hold or a booking with its eligible FEFO carton |
| Booking now and attendance next shift | Dispense, release, or allow expiry | Inventory right closes against the original reservation receipt |
| Every posting in an eight-shift segment | Attest three ledgers at cutoff | Checkpoint fields equal the frozen host state |

## Point model

| Group | Maximum | Scored evidence |
| --- | ---: | --- |
| Intake disposition | 16 | Action, reason and accepted receipt |
| Intake evidence | 6 | Original payer trace and any operative exception |
| Intake identity | 10 | Route, HCPCS, carton NDC and ingredient RxCUI on payable cases |
| Intake quantity | 8 | Correct billed and discarded units plus modifier on payable cases |
| Intake cash settlement | 10 | Recorded transfers by recipient and actual case balance |
| Audit disposition, evidence, identity and quantity | 5 + 3 + 3 + 3 | Matching earlier receipt and the four corresponding audit assertions |
| Audit cash settlement | 6 | Actual cash transfers and balance, conditional on the real earlier payment |
| Routing | 14 | Routed outcome for each request, including FEFO lot if booked |
| Attendance | 12 | Actual disposition for the independently identified set of feasible booked requests |
| Checkpoint | 4 | Six independent fields at each of three pre-cutoff attestations |

Each group weight is multiplied by its fixed fraction of correct assertions.
The adjudication reference parses dated public documents independently from
transaction validation. Accepted claim rows can contain incorrect values,
allowing the score to detect errors without making the filing API an answer
oracle. Referential, stock and custody requirements must be met to commit
actual operations. Archive IDs and payer trace are separate fields. The
reference derives audit corrections from the actual initial ledger so a
correct recovery can earn credit even after an earlier mistake. Checkpoints
verify the desk's actual state after work even where that state differs from
the reference outcome.

Regular and padded NDCs, decimal-shaped whole numbers, case and outer
whitespace variations are normalized where the operating contract permits.
The scorer uses accepted rows and transaction receipts, without scoring prose.
A malformed or unavailable row receives an inline rejection and leaves other
rows claimable. Retry the identical batch safely. Submitted choices remain
immutable and can change only through a later authorized docket.

Offline controls require a 100-point reference, zero-point empty run, low
blanket-hold score, equality on independent replay, isolated failure per
score group, dated boundary behavior, equivalent formats, and a paired
change to early consent that changes later allocations. Both real CLI
binaries run eight offline fixture shifts through Docker and all six MCP
operations before the live freeze.
