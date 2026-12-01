# S8 · Tidal Atlas — survey, chartering and cold-chain custody

A fixed 80-watch voyage spans eight districts, 168 named sites and 608 directed legs. Each district charters a local skiff (0.8 m), cutter (1.5 m), tender (2.4 m) and carrier (3.6 m). The hull classes have four, three, two and one navigable phases per sounding respectively. Vessel locations and local clocks persist between commissions. Players receive dated traffic notices, instrument returns, cargo revisions and unrelated postal or shore traffic. No image input is required.

| Watches | Work | Lasting consequences |
|---|---|---|
| 1–32 | Four survey watches per district, 36 physical ticks per watch across four vessels. File 21 local postings and install two field kits at distinct, player-chosen sites. | Each kit creates a sample freezer and a recoverable cartridge. The assigned hull needs an original chart for the loaded exit it will eventually use. Two outlets can be surveyed and filed at each depot. |
| 33–48 | Two rounds of cartridge collection and return. Receive dated marine notices and remote release stamps, often for a lot in another district. | Actual cartridge landing validates the sample. Original samples stay at the field site. Advance clearance for one lot can be processed while others remain pending. |
| 49–64 | Two rounds of pilot bookings. Select vessel, offshore lane and service for the current date. | The pilot slot closes on first acceptance. Certain lots get a new release stamp, collar or launch time. A future cargo convoy must be reserved before the pilot trial. |
| 65–80 | Sixteen individual cargo commissions. Move from the retained vessel position, load at the actual freezer, clear a local feeder and arrange the ferry handoff. | A valid booking cannot create a missing original, chart certificate, release or cartridge. At Quay a relief crate enables partial delivery. |

Recovery and cargo watches each allow 60 operating ticks. The benchmark sets no model request limit. Progress, evidence and notebook entries stay in the same native session. A district watch advances the local game clock through operations only.

## Local conditions

| Regional notice | Affected loaded vessel's decision |
|---|---|
| Storm approaching the posted feeder | Use the marked reserve exit and lash the loaded crate before departure. Lashing costs two ticks. |
| Iceberg drifting into the channel | The applicable vessel's local window shifts forward one phase. Use a fresh sounding of the actual exit after loading; retain the original survey chart for insurance. |
| Civil piracy alert | Book a civilian escorted group during the lot's pilot window. An unreserved boat uses a later protected transfer. |
| Fog or low visibility | File the downstream landmark of the actual feeder after pickup so the harbour can release it from holding. |

Restrictions name the district, dated window and vessel class. Other drafts retain their normal clearance. Three later notices explicitly lift restrictions, and the other five specify the remaining affected class. Inshore feeder selection, offshore pilot lane and deep-ferry drift gate are three separate decisions.

## Current edition

Edition 8 applies the audited fulfillment rules and isolates customer source documents. The [offline rescoring of both v7 transcripts](../../docs/results/s8-fulfillment/) uses their original orders. To reproduce the earlier prompts and original grades, use the [frozen v7 task](https://github.com/sheepyedu/LongWorkMem-Bench/tree/c8d1b57/tasks/s8).

## Host scoring

| Dimension | Points | Objective scoring units |
|---|---:|---|
| Survey charts | 1.2 | 168 postings. Each gives one unit each for the correct destination and tide set, with a matching physical survey by the posted vessel. |
| Cartridge recovery | 1.2 | 16 cartridges. Deployment, recovery onto a vessel and landing at its home quay each earn one unit. |
| Release registry | 0.9 | The last valid filing for each of 16 lots by its departure deadline. Withdrawal cancels the old filing for that lot. |
| Weather pilotage | 1.5 | 16 pilot trips. Use of the chartered hull, passage on a navigable lane and protected clearance each earn one unit. |
| Cold freight | 2.7 | 16 shipments, seven units each: genuine pickup, physical feeder passage, certified express route, correct receiver, intact cold load, on-time transfer and final signed acceptance. |
| Tender settlement | 3.9 | Three equally weighted desks. Rank each desk by number of named contracts, then by invoice within the same coverage. |
| Customer delivery | 2.1 | 48 equally weighted cases. Each requires all three contracts and its parent lab signature. |
| Case custody | 16.5 | 48 cases. Each earns five equal units for advance inspector commission, witnessed measurement, archiving, lodging the original and attaching the archive return before departure. |
| Guaranteed customer delivery | 70 | 512 boxes with 12 units each. Six units are for component services: one each for pickup award, receiving award, correct desk and valid trace slip, plus two for expedited transfer to the correct desk. Six units are for a fully conforming delivery. Report complete acceptances out of 512 beside the score. |

Only completed game outcomes carry points. Usage and native compaction are recorded in the trajectory. For example, a missed release costs the release unit and prevents final signature, but preserves actual physical and cold-chain achievements. The host checks 843 objects against independent receipt counts after replay in a fresh Docker engine. Only the three player interfaces reach the engine. The host rubric, reference policy and result artifacts stay outside the player session. A technical failure is reported separately from a game failure.

## Run and verify

From the repository root, using Python 3.12, Docker, and a logged-in Codex CLI:

```sh
docker build -t longworkmem-tidal:folios80-v8 tasks/s8
python -m tasks.s8.codex runs/s8/terra
python -m tasks.s8.grade runs/s8/terra
python -m tasks.s8.codex_audit runs/s8/terra
python -m tasks.s8.review runs/s8/terra
python -m tasks.s8.controls
S8_DOCKER_TEST=1 python -m unittest discover -s tasks/s8/tests -t .
```

The reference pilot receives the same public orders, local panels and operation receipts as a participant. The Docker regression executes that policy, replays its entire voyage, verifies all 16 signatures, and rejects a modified receipt. Historical raw trajectories must be replayed using their recorded edition.

## Commercial charter edition

Each of the 16 marine shipments carries a primary sample, a blind duplicate and a calibration standard. All 48 commercial cases need contracted storage, assay and ferry capacity. The desks lock after watches 32, 48 and 64. The operator receives carrier/price/receiving-watch offers and dated amendments throughout the active window. A tender draft can be replaced up to the end of the lock watch. Each named carrier and each receiving watch accepts one case. Published lot priority resolves oversubscriptions. A losing request goes to spot without consuming either named resource. Earlier award networks affect subsequent net prices. A spot shipment can still physically arrive and receive a lab signature, but loses its customer's fully contracted acceptance.

Each desk contributes one third of the purchasing dimension. With 48 cases, the fraction is (named contracts + price bonus) / 49. For full coverage the bonus is the best feasible fully contracted invoice divided by the actual invoice. For partial coverage it is one minus the invoice divided by the all-spot bill (48 × 90 credits). More coverage always outranks less coverage, and within identical coverage a lower bill earns more. The 44-contract invoice of 1,560 earns 0.910998 of the desk maximum; the 48-contract optimum of 1,693 earns the full unit.

The default Codex entry point uses the native default compaction behavior. The separately labeled memory-stress run uses `python -m tasks.s8.codex runs/s8/stress --compact-at 48000`; the threshold is recorded in its run manifest. Run the same scenario and published terms for both conditions. The default score remains separately visible.

## Appointments and documentary custody

Field orders identify a case, a docket, an instrument and two action windows. Later routing notices use the docket, rather than the lot, to name the offices and panel. A roster amendment changes only the original field date. Commission the inspector 3–5 watches before that revised start; attend on the start watch or the next one. Lodge the returned original during the archive window. A duplicate remains permissible if the original was missed. Attach the accepted archive return and its proper panel in the parent lot's actual freight watch, before dispatch. Offices each have one simultaneous field slot and one archive slot per watch. The ordinary watch prompts do not repeat the user's outstanding appointments. All information needed for the complete schedule is available before its respective commitment.

## Retained-material dispatch

The warehouse ships 32 sealed boxes on each of the 16 freight watches. The field stations record the original tag, collection number and lane of 1,024 vials. The stores later relabel each vial. Packing records identify the two sleeves inside each box. Early station advisories can be revised for one lane or collection range. At dispatch the load list shows box IDs; earlier field, storage and advisory records determine where each box must actually go. Move each box to its required desk and record a matching original field tag and controlling bulletin. Equal-priority source vials are both valid evidence. Each box can be moved throughout its freight watch, including after the vessel sails.

## Customer source documents

On each freight watch, customers forward copies of the previously issued field, sleeve, packing, advisory and ticket-link records for 16 of the 32 boxes. The other 16 boxes have no customer copy at dispatch. The cohorts use disjoint pools of 16 source stations throughout the voyage. No original tag, sleeve, packing row, link or controlling advisory for those boxes is reissued in any other customer’s packet. All boxes must meet the same contract. Station originals remain in issue order, and the packet contains neither the selected destination and trace slip nor the signed pickup and receiving clearances. Enrollment is fixed by box ID for all participants. [Paired-document edition and results](../../docs/results/s8-folios/) · [Earlier guaranteed service](../../docs/results/s8-service/)

## Guaranteed cold-service calendar

Two advance bookings are needed for each box. The first office emits its terms on watches 1–32 and closes one 32-ticket book on every watch from 33 to 48. The receiving office publishes its independently amended terms on watches 33–48, then closes one book on each watch from 49 to 64. An offer consumes its carrier, loading bay and inspector as a unit. The office publishes actual signed clearances at the start of the next watch. A receiving draft must cite the actual pickup clearance, or standby if none was awarded. Only syntax is checked when drafting. At closing, only the latest well-formed draft is adjudicated. A mismatched receipt goes to standby and consumes no capacity. At freight time file the two clearances before routing. The latest well-formed presentation is checked on the first irreversible transfer. Incorrect clearances give ordinary service. Expedited service earns timeliness credit only upon arrival at the correct desk. Ordinary service still permits physical sorting and trace documentation. Every box has its own acceptance record.

Replay a current-edition archive using `python -m tasks.s8.grade RUN` and `python -m tasks.s8.service_review RUN`. On the original edition for the separate first-pickup short comparison use `python -m tasks.s8.warehouse_control audit CONTROL`. Its 32 tickets use the same amended offers and warehouse capacity rules as watch 33 in the voyage. [Earlier v6 evaluation](../../docs/results/s8-service/) · [Previous dispatch edition](../../docs/results/s8-recall/)

## Delivery and crew comparisons

Run `python -m tasks.s8.outcomes RUN` to report three different customer outcomes from the archived receipts: physical lab signatures out of 16, fully witnessed and contracted cases out of 48, and accepted whole consignments out of 16. A whole consignment needs its primary, duplicate and standard to qualify individually. Each consignment contributes 6.25 percentage points. The unit-level grade above preserves partial performance when individual cases miss deadlines.

To compare written handovers against an uninterrupted thread, first complete the normal run, then use `python -m tasks.s8.codex runs/s8/relief --relief-prefix runs/s8/terra`. Both must use the same game image, model, briefing and native compaction configuration. The host replays the original first 32 watches, checking every tool receipt and preserving all player-written notes. The replacement crews start fresh native conversations on watches 33, 41, 49, 57, 65 and 73. The first crew did not receive advance notice of the intervention; replacements know the eight-watch rota. Count the shared 32-watch prefix once when totaling actual experimental usage. [Historical custody audits](../../docs/results/s8-exchange/)
