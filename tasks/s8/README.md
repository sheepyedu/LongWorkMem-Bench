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

## Host scoring

| Dimension | Points | Objective scoring units |
|---|---:|---|
| Survey charts | 4 | 168 postings. Each gives one unit each for the correct destination and tide set, with a matching physical survey by the posted vessel. |
| Cartridge recovery | 4 | 16 cartridges. Deployment, recovery onto a vessel and landing at its home quay each earn one unit. |
| Release registry | 3 | The last valid filing for each of 16 lots by its departure deadline. Withdrawal cancels the old filing for that lot. |
| Weather pilotage | 5 | 16 pilot trips. Use of the chartered hull, passage on a navigable lane and protected clearance each earn one unit. |
| Cold freight | 9 | 16 shipments, seven units each: genuine pickup, physical feeder passage, certified express route, correct receiver, intact cold load, on-time transfer and final signed acceptance. |
| Tender settlement | 13 | Three equally weighted desks. Compare the actual invoice to the best fully contracted invoice on that desk, conditional on prior awards. |
| Customer delivery | 7 | 48 equally weighted cases. Each requires all three contracts and its parent lab signature. |
| Case custody | 55 | 48 cases. Each earns five equal units for advance inspector commission, witnessed measurement, archiving, lodging the original and attaching the archive return before departure. |

Within a dimension all listed units have equal weight. For example, a missed release costs the release unit and prevents final signature, but preserves actual physical and cold-chain achievements. The host checks 331 objects against independent receipt counts after replay in a fresh Docker engine. Only the three player interfaces reach the engine. The host rubric, reference policy and result artifacts stay outside the player session. A technical failure is reported separately from a game failure.

## Run and verify

From the repository root, using Python 3.12, Docker, and a logged-in Codex CLI:

```sh
docker build -t longworkmem-tidal:custody80-v4 tasks/s8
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

The host independently reports physical signatures, fully contracted signed cases, actual invoices and the cheapest fully contracted invoice conditional on each preceding award. For a desk with bill B and fully contracted optimum M, the surplus fraction is clipped to [0,1] from (2064 − B)/(2064 − M). The 2064-credit operating allowance is published to the player. Each desk uses its own invoice, so one expensive desk does not erase achievements on another. Cost efficiency and contract completion are distinct from passing the physical lab checks.

The default Codex entry point uses the native default compaction behavior. The separately labeled memory-stress run uses `python -m tasks.s8.codex runs/s8/stress --compact-at 48000`; the threshold is recorded in its run manifest. Run the same scenario and published terms for both conditions. The default score remains separately visible.

## Appointments and documentary custody

Field orders identify a case, a docket, an instrument and two action windows. Later routing notices use the docket, rather than the lot, to name the offices and panel. A roster amendment changes only the original field date. Commission the inspector 3–5 watches before that revised start; attend on the start watch or the next one. Lodge the returned original during the archive window. A duplicate remains permissible if the original was missed. Attach the accepted archive return and its proper panel in the parent lot's actual freight watch, before dispatch. Offices each have one simultaneous field slot and one archive slot per watch. The ordinary watch prompts do not repeat the user's outstanding appointments. All information needed for the complete schedule is available before its respective commitment.

## Separate operating-cost report

`python -m tasks.s8.operating RUN` reports the measured raw score and an additional delivery-and-compute score. The latter multiplies the raw score by (2 + min(1, 750000/U))/3, where U is noncached input + 0.1 × cached input + 3 × output. These are declared standard units, not vendor prices. The common allowance is a calibrated operating policy, does not end a run, and does not change raw credit. Missing usage cannot be replaced with zero. A perfect scripted solution is an attainability witness for the raw workload, not an empirical claim that a specific language model can achieve the same result under the serving allowance.

## Delivery and crew comparisons

Run `python -m tasks.s8.outcomes RUN` to report three different customer outcomes from the archived receipts: physical lab signatures out of 16, fully witnessed and contracted cases out of 48, and accepted whole consignments out of 16. A whole consignment needs its primary, duplicate and standard to qualify individually. Each consignment contributes 6.25 percentage points. The unit-level grade above preserves partial performance when individual cases miss deadlines.

To compare written handovers against an uninterrupted thread, first complete the normal run, then use `python -m tasks.s8.codex runs/s8/relief --relief-prefix runs/s8/terra`. Both must use the same game image, model, briefing and native compaction configuration. The host replays the original first 32 watches, checking every tool receipt and preserving all player-written notes. The replacement crews start fresh native conversations on watches 33, 41, 49, 57, 65 and 73. The first crew did not receive advance notice of the intervention; replacements know the eight-watch rota. Count the shared 32-watch prefix once when totaling actual experimental usage. [Calibration results and archived audits](../../docs/results/s8-exchange/)
