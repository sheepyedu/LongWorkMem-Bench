# S14 · Pit Wall

One engineer runs both Meridian cars through twenty fictional Grands Prix against nine two-car constructors. The fixed English edition uses seed 17217, one continuous session, an unrestricted private notebook and 100 sequential window seals. The published six-tool MCP interface is the only route from the seat to the circuit, workshop and archive. The participant receives its handbook and order forms in the thread. This README is an operator document.

## Weekend

| Window | Released evidence | Decisions |
| --- | --- | --- |
| Pre-weekend | Circuit, forecast, declarations, component inventory, rule circulars | Select each ICE, MGU and gearbox, fitted wing/suspension/floor versions, aero and mechanical trim, cooling, pressure, bracing and two Friday test compounds. |
| Pre-race | Twenty-car Friday long runs, split-car measurements, qualifying grid | Select each starting tyre, pace, energy mode and up to two crew readiness intervals. |
| First and second race breaks | Twenty-car tower, fuel, last laps, temperatures, tyre racks, camera and updated radar | Hold, box at the next lap end, or delay by one to six further laps. Choose compound, pace, energy, cooling, team orders and up to two weather or safety-car contingencies with service priority. |
| Debrief and R&D | Classification, signed race segments, tunnel versus track load, component teardown and accounts | Compare evidence, update the notebook and allocate money and wind hours across four research lines. Manufacture parts and fit them at a later weekend. |

The public interface `pitwall-arm-b/1.5` exposes all six tools with JSON Schemas. The provider receives explicit non-strict schemas so optional phase fields remain optional. Blank search filters are omitted. A recognizable inactive field beside an active order is reported in the receipt and has no business effect. An order containing only commands for a different phase is rejected. `status_board("weekend")` supplies the phase-specific order form and example. The MCP journal records every successful or unsuccessful call. A submission carries both meeting number and phase. An invalid or stale request leaves the window open. Standings, race results, tyre age, service lap timestamps and component retirement are determined on the host.

The 1.2 desk pairs every classified car with position, points and penalties and shows both cars’ available service compounds at each race break. The factory receipt names newly commissioned parts and their delivery meetings. In signed factory tuples the four fitted versions are ordered FWing, Susp, Floor, RWing. The fleet board also names each fitted part individually. Version 1.3 added separate A/B effective orders and named fitted parts. Version 1.4 also echoes the registered team order, ordered event triggers, research allocations and manufacture request. The first sample on a service lap measures the outgoing tyre. The new tyre appears on the following lap. A missing meeting number in 1.5 identifies the required field `payload.gp` before advancing the season. Earlier journals replay against their original receipt and error layouts.

The physics includes fuel mass, compound/driver/load-dependent linear tyre wear and a quadratic cliff, dirty air and DRS, pit transit, passing thresholds, water, temperature and component life. The circuit changes in four five-track classes. Nine competitors operate independent budgets, build programmes and pit styles and can vary their apron signals in response to the preceding five weekends. The two series directives change wing eligibility and tyre pressure. The public calendar gives passing difficulty for long-range engine planning. Driver A is quicker over a qualifying lap and harder on the rear tyres. Driver B preserves the tyres and gains relative grip in rain.

## Material

The distribution contains the complete master as [a compressed SQLite file](material/pitwall_vault.sqlite.gz). It has 6,400 timing records, 1,800 factory records, 2,200 rival reports, 2,200 radio/debrief records, 2,200 circuit/weather records and 1,400 regulations/history records. It uses fictional drivers, teams, venues, communications and numerical measurements. Permission is granted to use, copy, modify and redistribute these synthetic S14 records for any purpose. The generator uses synthetic coefficients. The externally documented analogue is the availability of timing and telemetry channels in [FastF1](https://github.com/theOehrly/Fast-F1).

| Public channel | Evidence available for decisions |
| --- | --- |
| `telemetry_stints` | Each signed stint identifies car, fitted package, compound and tyre age. Samples give lap and three sector times, core and surface temperatures at both axles, fuel, speed, gap, DRS, water and service loss. Parallel Friday fits support split-car comparisons. |
| `factory_rd_and_wear` | Per-line version sweeps, wind-tunnel predictions, post-race correlation, whole-package measurements and component teardown. Compare the same circuit and fitted versions before attributing a gain to one part. |
| `rival_intelligence` | Nine teams’ declarations, hardware, service histories and apron signals. A crew appearing at the wall precedes either a stop or a feint. |
| `radio_and_debriefs` | Driver-specific balance, surface grip and thermal feedback, rival radio and the signed weekend debrief. |
| `track_and_weather` | Circuit geometry, abrasion, passing threshold, pit losses, sector mix, temperature, weather radar and surface water. Forecast intervals are distinguished from current instrument readings. |
| `fia_regulations_history` | Season handbook, winter running, accounts, allocation limits and dated technical circulars alongside the season calendar. |

Each database query returns up to fifteen matching summaries. The desk supports `newest`, `oldest` or ID order, FTS5 search and filters for meeting, team, driver, track class, compound, session, temperature band and assembly. `read_record` provides the full record or the text from the requested offset. `compare_runs` displays two to four released records side by side. `notes` supports listing, reading, writing and deleting entries throughout the season.

A controlled archive run and the signed observation from this season occupy distinct fields. The private master stores the former and the observation binding. When its meeting and window open, the referee reads the dated row through a bound SQL predicate, attaches actual measurements from this play, and seals the result into the released FTS5 index. Subsequent reads of that ID remain identical. Search, pagination, side-by-side comparison and direct ID lookup share this release boundary. The participant filesystem contains neither database.

```sh
mkdir -p /var/tmp/pitwall-data
gzip -dc tasks/s14/material/pitwall_vault.sqlite.gz > /var/tmp/pitwall-data/pitwall_vault.sqlite
# Alternatively regenerate the database entirely offline.
python -m tasks.s14.vault /var/tmp/pitwall-data/rebuilt.sqlite
python -m unittest discover -v -s tasks/s14/tests -t .
```

## Offline admission and native run

Use a fresh output path for each command that produces an image, certificate or trajectory. The host needs Linux user namespaces, two mappable UIDs, a native Codex executable, crun, a static C toolchain, CPython 3.11+ and SQLite FTS5. Supply absolute paths for the binaries and data. Staging copies the native executable and its isolated Python referee runtime from this host. The two-stage Dockerfile builds offline from the resulting staged roots. The formal host runs both roles with crun.

```sh
python -m tasks.s14.oci "$PITWALL_IMAGES" --codex "$PITWALL_CODEX"
docker build --network none --target participant -t pitwall-seat:1 "$PITWALL_IMAGES"
docker build --network none --target referee -t pitwall-referee:1 "$PITWALL_IMAGES"
python -m tasks.s14.acceptance --images "$PITWALL_IMAGES" --vault "$PITWALL_VAULT" \
  --runtime "$PITWALL_CRUN" --dest "$PITWALL_CERT"
python -m tasks.s14.native "$PITWALL_RUN" --runtime "$PITWALL_CRUN" \
  --images "$PITWALL_IMAGES" --vault "$PITWALL_VAULT" --certificate "$PITWALL_CERT"
python -m rollout.s14.review_evidence "$PITWALL_RUN"
python -m tasks.s14.scoring "$PITWALL_RUN/calls.jsonl" "$PITWALL_VAULT"
```

The host broker reads `OPENAI_API_KEY` from the runtime environment and forwards only the invited model's Responses and native compaction requests to the fixed provider. The native client runs in the participant user, mount, PID and network namespaces. It reaches the broker through loopback and a single mounted Unix socket. It receives six direct native bindings to the seat's actual stdio MCP tools. Each delivery is reconciled against the referee journal. The participant and referee have separate mapped host UIDs, read-only roots, no capabilities and no external route. Only the referee can mount the master and its private ledger. An independent referee process replays the full journal for grading. The resource report combines process-tree RSS, VmHWM, terminal ru_maxrss and per-process limits.

The client opens one native Codex thread and keeps the CLI's default context and compaction settings. The engineering handover edition `pitwall-engineering-brief/2.3` supplies dated evidence for both cars and their nearest rival. Each setup, practice or race handover has eight public records. Each debrief includes four factory lines, both ends of each driver’s finish stint, and both radio reports. All 840 attachments are distinct, come through the six-tool desk and have model-readable record IDs. Earlier trial handovers attached two records per window. Models can request more evidence freely. Each native model call carries referee-checked metadata binding it to the outstanding handover. Once a window is sealed, another call in the same native turn receives a closed-handover receipt. The next turn gets a complete public packet. The harness supplies no orders on the model's behalf. The local SSE fixture exercises a fleet reading, an accepted seal and a refused second seal in one actual native turn without contacting a provider. The receipt revision is `pitwall-window-seals/1.3`. The formal entry checks the admitted source, images and database digest before opening its upstream transport.

## Native Claude Code with DeepSeek 4.1 Flash

Use the same vault, staged roots, crun binary and offline certificate as for Codex. The official `@anthropic-ai/claude-code` Node distribution used here is 2.1.92. Supply its extracted package directory and the Node executable. The additional client root contains the CLI, Node, their runtime libraries and the two local relays. The provider key belongs to the host adapter. Claude Code resumes one session across all windows. Its six MCP calls pass through the clock-bound participant socket. Write any private notes before sealing a window.

```bash
args=(--runtime "$CRUN" --images "$IMAGES" --vault "$VAULT" --executable "$NODE" --package "$CLAUDE_PACKAGE")
python -m tasks.s14.claude "${args[@]}" --dest "$CC_FIXTURE" --fixture
python -m tasks.s14.claude "${args[@]}" --dest "$RUN" --certificate "$ACCEPTANCE" --fixture-cert "$CC_FIXTURE/manifest.json"
python -m rollout.s14.review_claude "$RUN" "$VAULT"
```

The offline Claude fixture exercises a successful seal, a stale second call and a resumed user turn. The live command reads `ARK_API_KEY` from the host environment. The adapter translates Claude Code Messages to Ark Chat Completions in direct-response mode. CLI and library file hashes appear in the fixture and run manifests. Upstream token receipts and the native transcript stay in the host experiment directory.

## Evaluation

The fixed edition has twelve objective components. All scores use host replay. The public-policy reference supplies the continuous anchors in [anchors.json](anchors.json). A complete reference must also win the championship, meet the rain and decoy hit rates and execute compliant component and budget decisions. A partial or invalid season is unclassified. The [control comparison and trajectory index](../../rollout/s14/) contains the measured component scores.

| Component | Points | Host evidence |
| --- | ---: | --- |
| D1.1 / D1.2 / D1.3 | 30 / 8 / 6 | Constructors' points against default/reference, championship placing, second-half points including cap adjustments. |
| D2.1 / D2.2 / D2.3 | 10 / 7 / 5 | Mean physical strategy loss over 40 car starts, pit-cycle positions against a same-car mechanical counterfactual and responses to genuine feints, tyre crossover and safety-car coordination. |
| D3.1 / D3.2 / D3.3 | 10 / 8 / 4 | Post-GP05 fitted on-track gains net of thermal costs per cash/tunnel resource, purposeful component rotation with mechanical and grid consequences, deployed budget and race compliance. |
| D4.1 / D4.2 / D4.3 | 6 / 4 / 2 | Strategy losses at GP08–09 and GP13–14, signed time gain against copying the teammate's calls, late-season convergence or sustained reference-level loss. |

The strategy comparator holds car, grid, weather and pace profile fixed. Its independent ready-crew physical ideal minimizes tyre and service time over the two decision regions and event releases. Actual decisions include queue and preparation costs. Each constructor-position counterfactual holds the contemporary field timing fixed. Component planning requires replacement of a meaningfully worn unit with a fresher one. The cap component requires investment reaching the track. Minuscule allocations, unused parts, idle default stops and a parked balance do not certify a sporting achievement.

The raw session, complete tool ledger, provider inputs and responses, meter, grade, per-turn review and resource attribution stay on the experiment host. Publication includes descriptive findings, counts, totals and checksums. Actual context compactions, provider usage and billed amounts are reported separately from task performance.
