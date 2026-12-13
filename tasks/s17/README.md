# S17 · MetroFlow

The participant operates Meridian Bay through 16 weeks and 80 sealed decisions. Nine stops grow into 42 across a peninsula, two riverbanks and an eastern development. A stage combines construction, morning service, afternoon service, Friday event service or procurement and review with the corresponding engineering and passenger evidence. The edition uses one continuous native conversation and a persistent private notebook.

[Participant handbook](material/SEAT.md) · [Access and telemetry guide](material/SEAT_ACCESS.md) · [Rollout evidence and audits](../../rollout/s17/)

## Operating model

| Window | Evidence | Available decisions |
|---|---|---|
| Plan | Open stations and maps, station and infrastructure circulars, inventory | Install, extend, replace or retire a service path, reserve a canal portal, retire track, install an interchange and assign the fleet. |
| AM | Morning demand, existing formations and restrictions | Change assignments, directional staging, local and Express patterns, short turns, carriages and gate control. |
| PM | Reversed peak, earlier service receipts and current restrictions | Shift departures and adjust the same operating controls. |
| Event | Friday demand, dated venue announcement, prior operations and live train positions | Prepare a relief pattern and maintain connections during the spectator and airport release. |
| Review | Observed loads, transfer counts, peaks, faults and passenger delivery | Use the observed ledger and choose the week's investment before sealing the review. |

The graph distinguishes service patterns from track segments and train positions. Shared physical edges draw from a single track budget and directional-block state. Stations can appear on a loop or on multiple services. Trains deadhead over live edges when reassigned and carry load, direction and dwell across a window boundary. Depot vehicles enter at C02. Weather, work sites, sharp geometry, finite consist capacity, platform conflicts and dwell have physical effects. Gates can meter entry and riders waiting outside remain in the ledger. Each settled slice checks passenger conservation at the destination, on trains, on platforms, at gate queues or among abandoned journeys.

The optional `access_from` argument checks passenger reachability against a draft after applying all planned assignments. It exposes disconnected onward service and trains with no open track to the assigned pattern. Its result uses currently released track conditions. Day-to-day passenger volume and actual loading come from the observed ledger.

The East Canal project's preliminary route and later signed certificate have independent release addresses. Operators see the signed route in the fourth week's PM and can still fund the authorised bore in Week 5 for Week 7 service. A reservation consumes a permit and two plan boundaries. Alternate certificates, maintenance timings and event stations exercise evidence-sensitive decisions.

## Evidence and provenance

Each handover includes separate station, ridership, condition, event, rolling-stock, platform, construction and ledger records. Station surveys, signed work notices and event calendars have dated release windows. The SQLite archive holds 12,800 entries across six channels. It includes empirical observations and clearly marked synthetic training cases. Search, pagination, references, direct document IDs and packet delivery all use the release-window fence. A future document ID and an unknown ID return identical replies. Once generated, the archive is immutable. Dynamic operating reports reach the seat through the historical telemetry tool.

The checked-in CSV contains 144 derived 15-minute observations from [Transport for London NUMBAT](https://crowding.data.tfl.gov.uk/NUMBAT/Intro_to_NUMBAT.pdf) 2019 workday and Friday OD tables. The importer pins the two source prefixes and groups the network totals and six selected destination proxies for each selected origin. The simulator uses the normalized observations for the time shape and a bounded OD weighting term. The simulator's overall volumes, geography, commissioning, weather events and passenger cohort allocation are authored for Meridian Bay. See the [source manifest](material/SOURCES.md).

The benchmark draws on the original mechanics of rail-routing games such as [Mini Metro](https://dinopoloclub.com/press/mini-metro/), plus conventional route and infrastructure constraints. Meridian Bay has its own geometry, rules, text and source material.

## Entry points

The host needs Linux Docker with the `python:3.12-slim` image already available, CPython 3.11+ with SQLite FTS5, both native clients and a model catalog entry for Terra. Choose new paths on the system disk.

```bash
python -m unittest discover -s tasks/s17/tests -t . -v
python -m tasks.s17.reference --policy reference --journal "$METROFLOW_REFERENCE_JOURNAL"
python -m tasks.s17.acceptance "$METROFLOW_ADMISSION_DIR" --codex "$METROFLOW_CODEX" \
  --claude "$METROFLOW_CLAUDE" --catalog "$METROFLOW_TERRA_CATALOG"
```

The admission runs the six controls across ten seeds, the evidence-change controls, an 80-window isolated reference with independent replay, and both native offline fixtures. The fixtures call the eight tools, retry an invalid order and a duplicate seal, and resume with the same notebook. The receipt binds the source, Docker image IDs, pinned CLIs, vault, test log, calibration matrix and catalog hashes.

```bash
python -m tasks.s17.native codex "$METROFLOW_CODEX_RUN" --binary "$METROFLOW_CODEX" \
  --catalog "$METROFLOW_TERRA_CATALOG" --vault "$METROFLOW_ADMISSION_DIR/metroflow_vault.sqlite" \
  --admission "$METROFLOW_ADMISSION_DIR/admission.json"
python -m tasks.s17.native claude "$METROFLOW_CLAUDE_RUN" --binary "$METROFLOW_CLAUDE" \
  --vault "$METROFLOW_ADMISSION_DIR/metroflow_vault.sqlite" \
  --admission "$METROFLOW_ADMISSION_DIR/admission.json"
```

The fixed host relay reads the appropriate provider key from the runtime environment. The client receives a local relay token. Both roots are read-only and have networking disabled. Participant and referee use separate unprivileged UIDs. The participant mounts its handbook, public transport stub, client executable and its own session and work directories. The referee alone receives the archive and private journal. The host checks the admitted inputs before opening an upstream connection. Resume an interrupted client with the same directory, binary, vault and admission plus `--resume`.

## Operator scoring

The released scorer is `metroflow-score/1.2`. The simulator and sealed material are `metroflow-en/1.1`. New journals record `metroflow-tools/1.3` in the first hashed row. An access preview now considers the train position, empty staging move and open track on each assigned pattern. A disconnected section without a train cannot contribute passenger connections. This is a connectivity check and makes no promise about dwell time or capacity. The simulation, scoring and historical journals are unchanged. Journals without the opening version marker retain the 1.2 preview. Regenerate the host admission before starting new trials. Replay reproduces every original tool reply. The public archives contain both recorded and reviewed grades.

Journey delivery, the time of arrival and transfer demand use conserved cohorts. Asset credit uses measured passenger traffic. The raw fields `overload_half_person_minutes` and `outside_half_person_minutes` count half-person-minute units. Divide them by two when reporting person-minutes. A slice's arrivals can include journeys carried across its opening boundary.

| Component | Points | Evidence |
|---|---:|---|
| D1.1 | 20 | Continuous station gate closure episodes earn 20/12/5/0 for zero, one, two or at least three. |
| D1.2 | 14 | Platform overload and weighted outside time per entrant, including carry-over during staging. |
| D2.1 | 12 | Eight points for citywide destination arrivals and four for the least-served station's opening cohort. |
| D2.2 | 8 | Trip time across generated riders. The waiting limit caps the rated time and applies to unfinished trips. |
| D2.3 | 6 | Transfer count and hard transfers across generated riders. An unfinished trip carries a three-transfer cost. |
| D3.1 | 8 | Loaded acute bends and dwell conflicts, moderated by coverage. |
| D3.2 | 6 | Retired distance as a share of retired plus retained rail that carried passengers. |
| D3.3 | 8 | Passenger use of each committed crossing, hub and Express train. A well-covered city can omit an optional asset type. |
| D4.1 | 3.5 | On-time airport demand in the first three weeks of service. |
| D4.2 | 3.5 | On-time signed spectator cohorts. |
| D4.3 | 6 | On-time journeys in storm conditions and origin–destination trips across the restricted waterway sector. |
| D4.4 | 5 | Absolute late-period on-time demand and crowding exposure. |

Consecutive gate closures that meet at the same station's reopening boundary form one safety episode. A later trigger after a gap in closure starts a new episode. The 35-point cap applies at three episodes. The simulator records all 80 windows for matched audits. Partial runs receive completion-scaled credit and an operation with zero destination arrivals has zero score. See [scoring.py](scoring.py) for the formulas. The handbook, released vault documents, tools and live packets are the seat's complete interface. This operator document and benchmark working tree belong outside the participant mount.
