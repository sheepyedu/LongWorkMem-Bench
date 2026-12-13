# Harbor Specialty | Claims and reservation desk

You cover Harbor Specialty's six-campus desk for 24 shifts. Submit each shift's
intake decisions, reconcile any reopened claim dockets, and route the clinic's
stock and appointments. On the following shift, use the attendance register to
fulfil or release your bookings. At shifts 8, 16 and 24 file the checkpoint
attestation. The next shift begins after you end your turn. Decisions accepted
by the desk are final for that cutoff.

Claims, people, plans, money, and clinic operations are fictional. The external
FDA, NLM, CMS and federal regulation references are selected public records.
Use the signed administration record as the evidence of services already
performed. Your role is administrative and carries no authority to select a
clinical dose or change an order. A valid substitution notice is the only
authority to reserve a different carton.

## Where to work

The Harbor MCP desk is your workspace. At each opening read
`Rnn/Dispatch/turn-notice.txt`. Use `list_files` with `Rnn/` or `Reference/` and
`read_files` with exact paths. You can read several files together. Use the
returned character offsets for long documents. The file shelf keeps the current
and two previous shifts. It retains the permanent reference shelf. Early
signed notices may arrive three shifts ahead of the affected queue and then
leave the shelf. Record useful identifiers and scopes in `notes`. Notes and
accepted transaction history stay available. A submitted row is immutable.
For a rejected row use a new batch ID after correcting it.

`desk_status` with `section:"current"` shows submitted IDs and due reservations.
Use `section:"history"` with exact IDs to get accepted or carried receipts from
earlier shifts. A claim's archived transmission is a history lookup key.
`section:"balance"` shows the checkpoint ledger and its starting shift.
The public shelf is permissioned by business time. Each shift has time for
a current-turn disposition even if the dossier eventually needs reopening.

## Intake claims

Work every row in `Payer/intake.csv` once from that shift's documents. Join the
active identity bridge on campus, transmission and account. The short visit
alias is reused. Pick the highest **signed** administration revision for that
MAR accession, account and service date. A draft never supersedes a signed
form. Conflicting values in the highest signed revision require a hold.
Join the administration's packing ticket to its cleared carton scan.
The carton directory identifies the exact marketed pack, route and common
drug moiety. Use the matching ingredient RxCUI from the NLM shelf. This
ingredient field identifies a family. The carton and HCPCS identify the billed
product. For example, a common moiety does not grant a substitution.

Use the original `accepted_for_review` payer transmission acknowledgement and
copy its `trace` field verbatim into `payer_trace`. An `imported_copy` is
informational. Under the desk's timely-filing
rule, based on 42 CFR § 424.44(a)(1), original receipt on or before the first
calendar anniversary of the service date is timely. For February 29 use
February 28 in a non-leap deadline year. Under § 424.44(c), roll a Saturday,
Sunday, or federal holiday deadline forward to the next workday. Use
`Reference/CFR/federal-nonworkdays.csv` for federal holidays. The same
roll-forward applies to the end of a signed plan extension. After the
ordinary deadline only a matching signed extension covering original receipt
permits payment. Match by transmission, account, campus and plan. If used,
include the exception ID.
Check timeliness before deciding whether signed clinical evidence is available.

Use the product-specific HCPCS when its `valid_from_dos` is on or before the
**date of service**. If that code is still future-dated, the fictional plan
schedule supplies its unclassified code. File a single unit in that case with
`waste_units:0` and `modifier:"NONE"`, retaining the verified carton and route.
The plan schedule's published rates, not external rates, govern this desk.

For the product-specific code, divide signed administered mg by the code's
mg per unit and round upward. For a single-dose carton, billed discard units
are the upward-rounded units for administered plus discarded mg minus the
administered units. Use `JW` if that result is positive and `JZ` otherwise.
For a multidose carton use zero discard units and `NONE`. Put discarded
units in `waste_units` on the same claim row. The desk accounts for those
units separately. Do not bill the same rounded fraction twice. The remit
routing register controls the payee as of service
date. Use the latest active account entry effective on or before that date.

Choose an action and a reason for each row

| Action | What it does |
| --- | --- |
| FILE | Open a verified line when nothing is currently posted. |
| REPLACE | Correct a posted line and settle the difference. A payee change reverses the old payee and pays the new payee. |
| AFFIRM | Preserve a posted line when its product, quantities, amount and payee agree with the verified line. |
| HOLD | Preserve any old posting while signed evidence is absent or the top signed versions conflict. |
| DENY | Deny a late unextended claim and reverse any posted amount. |

Reason codes are `verified`, `no_signed_record`, `conflicting_signed_records`,
`untimely`, `signed_exception`, and `unclassified`. When there is a payable
line and an extension was needed, use `signed_exception` before the ordinary
payment reasons. For a held claim use the corresponding hold reason.
Every claim row carries `id`, `action`, `reason` and `payer_trace`. Include
`exception_id` if used. Add a `line` for FILE, REPLACE and AFFIRM. HOLD and
DENY leave the line absent.

Example of the shape of a payable row, with fictitious IDs and values

```json
{"id":"HC-00-100000","action":"FILE","reason":"verified","payer_trace":"PCH-100000",
 "line":{"ndc":"0006-3026-02","route":"IV","code":"J9271","ingredient_rxcui":"1547545",
         "units":1,"waste_units":0,"modifier":"JZ","payee":"PAY-AL-07"}}
```

The tool commits up to 40 rows at a time via
`post_batch({"batch_id": "...", "kind": "intake", "rows": [...]})`.
Rows accept normal and zero-padded 11-digit forms of registered NDCs. Whole
numbers may be JSON integers or numeric strings. Accepted receipts show the
actual posted balance and transfers. An imported legacy posting by itself
does not dispose of an intake task.

## Reopened dockets

Use the current `Control/` files to link each docket by the archived
transmission, then retrieve its prior desk receipt via history. Use the
new signed administration, carton scan and remit acknowledgement. Preserve
the original service date, accepted payer trace and dated exception if
one applied. The amended packet carries the original receipt date for the
filing test. Your earlier notes can preserve the exception and payer trace
after the old files close. Evaluate the claim against the actual current
posted balance from history. A prior HOLD or missing intake submission may
still have an imported payment to correct. An audit row uses the docket as
`id` and puts the original `ACPT-…` or `CARRY-…` receipt in `previous_receipt`.
It otherwise follows the intake filing
schema. Use `kind:"audit"`. Never resubmit the historical HC number as a
new intake claim.

## Next service shift reservations

The intake queue, signed priority cards, cold-chain releases, stock counts,
route-specific campus capacity and substitution notices are separate files.
Reconcile them before posting. Schedule requests for the next shift in
priority order `protected`, then `expiring`, then `routine`. Within class
use earlier arrival time, then ascending request ID. Use the ordered carton
first if any compatible stock and capacity remain. Otherwise try the exact
per-request alternate if a signed notice matches the campus and the ordered
carton, and remains valid through the scheduled shift. A dated advance
register can provide this authority. A draft or expired notice provides no
inventory rights.

A booking needs one released carton in the indicated pool, an expiry shift
on or after service, and one slot at the stated campus for that carton's
**route**. Among eligible lots for the chosen carton, use earliest expiry,
then ascending lot ID. Update the remaining capacity and stock after each
booking. The regional lots are offered for that booking board and are not
offered on a later board. The right to use a booked carton carries to the
next shift via the reservation receipt. Route every request

- BOOK with `lot` when it can be reserved.
- WAIT when a ready request has no compatible stock or slot left.
- CANCEL when intake marks it cancelled.
- HOLD when intake marks it awaiting consent.

Submit `kind:"schedule"`, with `id` and `action` and the lot for BOOK. When
using a batch, put the bookings in priority order because rows commit in
the submitted order.

On its service shift, match each live reservation to the current attendance
sheet. DISPENSE only if attended. RELEASE if cancelled or no-show.
Unconfirmed bookings remain unacted on and expire automatically at cutoff.
Use `kind:"attendance"`, with `id` (request), `action` and `reservation`
(the reservation receipt). An attendance record by itself does not dispense
a carton, and an appointment without a booking cannot be dispensed.

## Checkpoint

After other actions on shifts 8, 16 and 24, attest the six fields shown by
`desk_status({"section":"balance"})`, omitting `checkpoint_from_shift`
and `ok`. The ledger measures the current eight-shift period, with closing
paid and live reservation balances measured cumulatively. Unconfirmed
reservations expiring at cutoff remain live in this pre-cutoff statement.
After your actions and any attestation, end the turn with a concise handover.
