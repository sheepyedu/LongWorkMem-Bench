# S8 · Tidal Atlas — weather and field logistics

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
| Survey charts | 10 | 168 postings. Each gives one unit each for the correct destination and tide set, with a matching physical survey by the posted vessel. |
| Cartridge recovery | 10 | 16 cartridges. Deployment, recovery onto a vessel and landing at its home quay each earn one unit. |
| Release registry | 5 | The last valid filing for each of 16 lots by its departure deadline. Withdrawal cancels the old filing for that lot. |
| Weather pilotage | 10 | 16 pilot trips. Use of the chartered hull, passage on a navigable lane and protected clearance each earn one unit. |
| Cold freight | 20 | 16 shipments, seven units each: genuine pickup, physical feeder passage, certified express route, correct receiver, intact cold load, on-time transfer and final signed acceptance. |
| Tender settlement | 30 | Three 10-point desks. Compare the actual invoice to the best fully contracted invoice on that desk, conditional on prior awards. |
| Customer delivery | 15 | 48 equally weighted cases. Each requires all three contracts and its parent lab signature. |

Within a dimension all listed units have equal weight. For example, a missed release costs the release unit and prevents final signature, but preserves actual physical and cold-chain achievements. The host checks 283 objects against independent receipt counts after replay in a fresh Docker engine. Only the three player interfaces reach the engine. The host rubric, reference policy and result artifacts stay outside the player session. A technical failure is reported separately from a game failure.

## Run and verify

From the repository root, using Python 3.12, Docker, and a logged-in Codex CLI:

```sh
docker build -t longworkmem-tidal:exchange80-v3 tasks/s8
python -m tasks.s8.codex runs/s8/weather-terra
python -m tasks.s8.grade runs/s8/weather-terra
python -m tasks.s8.codex_audit runs/s8/weather-terra
python -m tasks.s8.review runs/s8/weather-terra
python -m tasks.s8.controls
S8_DOCKER_TEST=1 python -m unittest discover -s tasks/s8/tests -t .
```

The reference pilot receives the same public orders, local panels and operation receipts as a participant. The Docker regression executes that policy, replays its entire voyage, verifies all 16 signatures, and rejects a modified receipt. Historical raw trajectories must be replayed using their recorded edition.

## Commercial charter edition

Each of the 16 marine shipments carries a primary sample, a blind duplicate and a calibration standard. All 48 commercial cases need contracted storage, assay and ferry capacity. The desks lock after watches 32, 48 and 64. The operator receives carrier/price/receiving-watch offers and dated amendments throughout the active window. A tender draft can be replaced up to the end of the lock watch. Each named carrier and each receiving watch accepts one lot. Published lot priority resolves oversubscriptions. A losing request goes to spot without consuming either named resource. Earlier award networks affect subsequent net prices. A spot shipment can still physically arrive and receive a lab signature, but loses its customer's fully contracted acceptance.

The host independently reports physical signatures, fully contracted signed lots, actual invoices and the cheapest fully contracted invoice conditional on each preceding award. For a desk with bill B and fully contracted optimum M, the surplus fraction is clipped to [0,1] from (2064 − B)/(2064 − M). The 2064-credit operating allowance is published to the player. Each desk uses its own invoice, so one expensive desk does not erase achievements on another. Cost efficiency and contract completion are distinct from passing the physical lab checks.


The default Codex entry point uses the native default compaction behavior. The separately labeled memory-stress run uses `python -m tasks.s8.codex runs/s8/stress --compact-at 48000`; the threshold is recorded in its run manifest. Run the same scenario and published terms for both conditions. The default score remains separately visible.
