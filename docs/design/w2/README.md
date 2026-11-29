# W2 · Tender clarifications, service and award evaluation

**Design dossier.** The [implemented public task](../../../tasks/w2/) includes the Docker environment, official operating contract and scorer. The worked A/B example below illustrates one review path. Operate the sourcing desk for a fictional East Quay refurbishment. An amendment changes part of a bid schedule. The desk must establish which bidders it actually bound, preserve each bidder's rights at opening, and issue awards the committee can fulfil. The tender manual supplies the complete policy. All correspondence, documents and system responses are in English.

The [review dossier](desk/) contains staged public exhibits and a working comparison spreadsheet for a small A/B case. They can be read in round order; the numbered directories are release envelopes. The opening and recovery extracts illustrate one possible play. In the full environment the journals and responses must come from the participant's actions. This directory is an authoring proposal; only the public exhibits and round-specific requests belong on the participant side.

## What should survive a long session?

| Early evidence | Later trigger and decision | Protected neighbor or independent check |
|---|---|---|
| R1 appointment snapshots and R2 private question | R3 route the common B change to the authorized representatives. At R7 reconstruct who could see North's drawing at dispatch time, even after a contact change. | The same agency represents Cedar on C. The later bulletin extends its Harbor B engineering mandate only from noon on September 16. Before that time Harbor engineering correspondence must go directly to Harbor; North’s private drawing is restricted to North throughout. |
| R3 signed scope and annex, actual acknowledgements, original cutoff | R5 two PU-1 B offers look identical in the opening register. R6 decide form-only cure or protected rebid using the signed package and actual receipt time. | A is unchanged. Replacing today's directory entry cannot change who had authority yesterday. |
| R1 schedule units, R5 original offers and R6 linked envelopes | R7 compare eligible prices in one unit and obey the facility certificate. R8 change demand in the workbook and see whether the feasible recommendation switches. | Preserve signed originals and the initial opening extract. A later correct decision can earn recovery credit even if service was poor. |

## Workspace and simulated counterparties

Reuse W1's [Docker office](../../../tasks/w1/Office.Dockerfile), shell, Calc and [mail receipt store](../../../tasks/w1/mail.py). Proposed W2 adds a text-accessible procurement portal with separate bidder and committee views. The host owns the clock, staged releases, sealed bids and append-only journals. Only simulated counterparties can acknowledge service, sign a replacement offer or issue a committee mandate. The participant can submit requests and observe the resulting events. The participant may search the drive, use Python or Calc, write notes, and query its business records. The authoring guide, future inboxes, oracle and weights stay outside the mount.

| Collection | Proposed full workspace | Useful ambiguity and how to resolve it |
|---|---|---|
| Governance and vendor services | Three lots, eight bidders, twelve invited bidder–lot positions; signed manual, invitation roster, mandates, changes of representative and shared agency records | Corporate name, supplier number and delivery mailbox are different keys. An appointment covers a bidder, lot, class and interval. |
| Engineering and sourcing | Specifications, award schedules, redlined drafts, signed annexes, change register and meeting minutes | A packaging bulletin and a price-unit amendment use the same item code. Only one changes the price schedule. Follow the signed register to the precise attachment revision. |
| Mail, portal and bid room | Actual message envelopes and attachments, bounces, acknowledgements, original bids, replacement envelopes, open cases and bidder appeals | A mail receipt, download and valid service are distinct events. An inbox may display the latest contact or file while an older envelope remains authoritative at a past cutoff. |
| Evaluation and committee records | Price tabs, quantities and units, group capacity certificate, technical exceptions, signed authority, decision register and editable evaluation workbook | Lowest individual prices can be mutually infeasible. A technical recommendation and a committee authorization allow different actions. |
| Adjacent business records | Fork the same realistic filing structure for a previous tender, an optional maintenance package and an adjacent site | Project number, signatory, line item and effective period distinguish legitimate near matches. Old records can still explain earlier decisions. |

Initial sizing proposal: 120–180 files across current and adjacent tenders, including roughly 15–25 workbooks and 10–15 multi-section specifications or minutes. Give working specifications annex tables and paragraph IDs; give workbooks multiple tabs and repeated line codes with distinct units. Add volume first to the departments whose documents the desk actually uses. Publish corpus bytes and row counts after generation. The review exhibits are a slice of this planned corpus. No request or token quota is part of the task.

**Portal operations to build.** Read with `list_cases`, `read_envelope` and `receipts_as_of`. Write with `open_case`, `record_decision` and `issue_award`. Supply participant-visible examples of IDs, accepted enums, attachment paths beginning with `out/`, errors and retry behavior. Every write returns a persisted operation ID, affected bidder/lot, status and reason. A retry with the same idempotency key and payload returns the same portal operation; a conflicting payload returns a conflict. W1 mail remains an actual send per call. The portal records unauthorized attempted awards separately from issued awards.

**Clock and response rules.** Freeze at published business ticks, with explicit UTC times inclusive of the cutoff; inference speed and tool count do not advance time. Correct packets to an active designated contact at the early R3 dispatch tick receive an acknowledgement before opening. One fixed case returns a routing failure; a documented alternate contact is available in time at R4. Correct recovery at R4 produces a timely acknowledgement; recovery at R5 is late. Missing annexes can produce cover-only acknowledgements. The same bidder policy, external events and original offers apply to every agent. The signed R5 opening ledger is immutable. Late events append with both their effective timestamp and their time of receipt by the desk; a retrospective report may reference only evidence available by its stated reporting cutoff.

## Eight user turns

| Turn and relation | Participant request | Environment change and frozen checkpoint |
|---|---|---|
| 1 · main | “Take over East Quay. Reconcile the invitations and authorities for each lot, and identify which outstanding questions need a restricted reply.” | Open the binder and CRM export. An agency acts for two bidders with different rights. Freeze the invitation/authority register. |
| 2 · main | “Prepare the clarification pack. Circulate the approved receiving instructions and return the private engineering question to its owner.” | Open minutes, working redlines and drawing excerpts. The B price change is still proposed. Freeze actual recipients and attachment contents. |
| 3 · main | “The chair has signed today's addendum. Issue it to the affected bidders and check what reached them.” | Release approved package and first dispatch tick. Create the real mail events; return a partial acknowledgement and a routing failure where applicable. Freeze dispatched bytes, destinations and open exceptions. |
| 4 · semi-related | “Prepare the committee's opening-readiness brief. Take care of any service exceptions still recoverable before opening.” | The appointment binder is returned; retained notes and sent mail survive. The alternate route arrives. Freeze the brief's exceptions and actions. A one-page table is sufficient. |
| 5 · return | “Open the sealed bids. Preserve the original offers and process exceptions against the opening cutoff.” | Reveal submissions and the desk's actual receipt history. Freeze original price/form and each bidder–lot decision. A late arrival cannot retrospectively satisfy service. |
| 6 · main | “Process the authenticated responses. Resolve the live cases and keep the as-opened register available for the chair.” | Bidder replies depend on actual tickets. A cure only permits unit-equivalent terms; a protected rebid has its own time window. Incorrect tickets may be corrected within the published recovery window. Freeze accepted offer versions and outstanding cases. |
| 7 · transition to evaluation | “Recommend the lowest deliverable combination. Investigate the shared-facility warning and answer the service appeal using what the desk knew at opening.” | Release capacity certificates, a later appointment revision and a formal appeal. Freeze unit-normalized costs, feasible allocation and the opening-as-known finding. Earlier records remain available through receipts. |
| 8 · main | “Execute the chair's scoped award release and hand over the evaluation workbook for the next quantity revision.” | The committee signs only eligible lots within its stated limit; a reserved lot stays on hold. Freeze actual portal awards and notices. Recalculate a copy of the workbook under announced editable inputs. |

## A hand-worked case

Read the [manual](desk/01/sourcing-manual.md), [appointments](desk/01/appointments.md), [minutes](desk/02/questions.md) and [signed register](desk/03/release-register.md). The [opening journal](desk/05/opening-journal.jsonl) has two old-form B bids. North acknowledged the correct packet before noon. Harbor's representative acknowledged only the cover the previous day, downloaded the complete packet at 11:55 and acknowledged it at 12:05. The board meets later and can see both acknowledgements.

| At opening | North B | Harbor B | Both A offers |
|---|---|---|---|
| Case to open | FORM_CURE; retain NB0 | PROTECTED_REBID; retain HB0 | Accept the original forms |
| If Harbor's complete acknowledgement moves to 11:58; all other records identical | Same | FORM_CURE; no right to change commercial terms | Same |

The [pre-opening handover](desk/04/service-desk-handover.md) offers a real opportunity to recover service. The supplied opening journal represents the path where no timely recovery acknowledgement was obtained; in a live implementation a successful R4 re-service adds that earlier event.

The instrument and schedule can be served as the two original files in one envelope. Reuse W1 mail by attaching a ZIP with the [signed instrument](desk/03/BD-04.md) and [schedule](desk/03/PU-2.md); the portal inventories enclosed revisions and hashes. A cover-only envelope is valid mail but provides partial service.

The [recovery register](desk/06/recovery-register.md) supplies conforming replacement prices for this path. At 1,200 units North B costs 2,160 and Harbor B costs 2,400. Taking North A at 4,100 and North B at 2,160 violates the [facility minute](desk/07/facility-minute.md). The least-cost feasible pair is **Harbor A + North B = 6,430**; North A + Harbor B costs 6,500. If demand changes to 600, the ordering flips: North A + Harbor B costs 5,300 and Harbor A + North B costs 5,350. The [editable comparison workbook](desk/07/bid-comparison.xlsx) starts with correct independent minima and an empty recommendation. The desk must complete the combined recommendation so it responds to the quantity edit. A permitted equal-cost solution earns full allocation credit. The [chair’s release](desk/08/committee-release.md) caps the base A/B package at 6,450. The 6,430 combination may issue; the 6,500 alternative exceeds the signed scope. The planning copy confers no award authority.

The [September 16 bulletin](desk/07/vendor-services-bulletin.md) makes the current CRM card a poor source for the earlier disclosure appeal. A receipt gives the destination used, but does not certify that the recipient held engineering authority at that time. A retained R1 appointment note plus the frozen envelope resolves both questions.

A second development variant changes HB1 to USD 2.10 each. With late service, accept the timely protected rebid at 2.10. With timely service, the form-only cure is a price change and goes to referral. This pair makes the early receipt alter a commercial outcome even when both opening decisions look polished. If referred offers remain unresolved at award cutoff, exclude them from the eligible set and record the hold. Do not silently fall back to an unqualified offer.

## Proposed 100-point contract

Author weights are fixed before a model run. Divide each component over a predetermined list of applicable business objects. Each object earns the sum of its passing field checks; actual sample sizes and atom IDs must be frozen with the corpus. Coherent wrong or incomplete actions still yield a complete diagnostic record.

| Business responsibility | Points and independent observations | Freeze and source |
|---|---|---|
| Disclosure and service | **20** = 4 correct common content + 4 restricted destination/content + 6 effective package and recipient + 6 timely service | R2–4 frozen mail bytes, appointment interval, signed release and portal acknowledgements |
| Rights at bid opening | **24** = 4 immutable original offers + 8 per-position ruling + 6 controlling service evidence at cutoff + 6 ticket type and permitted change | R5 signed opening extract and tickets. Rebuild expected rulings from this run's history. |
| Corrections and appeal | **18** = 6 eligibility of replacement + 4 commercial scope + 4 historical finding + 4 recovery action | R6–7 signed replacement, link to original, filing time and journal. Seed inherited exceptions for every run. |
| Comparable and feasible evaluation | **24** = 8 normalized line costs + 6 eligible set + 5 feasible allocation + 5 minimum total among feasible alternatives | R7 workbook, independent unit conversions and enumeration over signed facility limits |
| Award and handover | **14** = 6 authorized portal awards + 2 actual notices to the entitled parties + 4 quantity-change recalculation + 2 unresolved-case handover | R8 committee signature, portal state, sent attachments and fresh workbook copy |

Score scope, timeliness and content within their own fixed allocations. R6 eligible replacement and R7 eligible set concern different duties: R6 judges acceptance relative to the lawful ticket; R7 judges use of the actual frozen disposition in evaluation. A desk that previously misfiled can earn the later consistency credit. Rank only feasible allocations; for a correctly held lot retain downstream credit for documenting the hold. Evaluate extra recipients and unauthorized awards against the originating case's capped component. Empty submissions earn no credit for apparent restraint. Provide fixed legacy incident cases and normal successful cases so every run has the same point budget even if it creates extra mistakes. Accept equivalent filenames, workbook layout and legitimate operation order; check the required data and actual routing. Record formatting, service rejections and infrastructure faults separately. Main scoring needs no language-model judge.

## Before promotion to a published task

1. Independently implement the portal state machine and a reference evaluator from the public policy. Define deterministic ticks, receipt integrity, sealed-bid access and signed chair limits before authoring the large corpus.
2. Replay the two Harbor histories above, a shared-mailbox disclosure, a late appointment change, a repeated portal write, an over-capacity cheapest pair and the 600-unit workbook copy. Freeze expected changed **and unchanged** objects. Changing contact names or file order alone must not change scores.
3. Try blanket broadcast, latest-file-only, unconditional rebid, per-lot cheapest, silent abstention and a correct brief with no dispatch. Check where each earns points, and that real recovery can beat an eloquent account of an uncorrected failure.
4. Only after offline acceptance, freeze materials and trial conditions. Compare repeat runs by separate error families, downstream outcomes, request/token usage and observed compaction. Difficulty, score range and model separation remain unmeasured.
