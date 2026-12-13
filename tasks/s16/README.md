# S16 · Silent Meridian

One operator escorts two relief ships through a fictional 400-league passage. There are ten hulls, twenty aircraft, four wandering research capsules, three tide knots, two harbor lanterns, and two haze cells. Each fleet, deck, lattice, and tender decision takes effect on a shared integer-minute clock. A contact fades after 15 minutes. Its service deadline and signed records remain available through the dated desk.

The fixed English edition is `silent-meridian-en/1.2`, seed 17217, Arm-B. Its 72 simulated hours span six continuous operations of sixteen 45-minute watches and one frozen debrief each. A watch accepts one seal at its boundary. Event stops can create additional decisions inside a watch. The twenty aircraft, active watch, ship positions, available stock, and unresolved service obligations carry forward. See the [English seat handbook](material/SEAT.md) for the public rules.

The original convoy game takes route and provisions planning from the sailing genre and the ability to intervene at a pause from real-time strategy. The map, scenario, fictional equipment, rules, and materials were developed for this task. [Sailwind](https://store.steampowered.com/app/1764530/Sailwind/) · [FTL](https://store.steampowered.com/app/212680/FTL_Faster_Than_Light/)

## Evidence

The two NDBC buoys contribute 160 hourly samples of measured wind, wave height, and dominant period. Each hour retains the chosen measurement's exact UTC timestamp. The 2024-04-23 extract chooses the first complete reading in each hour at each station. The simulation reads those observations to set the watch's swell, drag, and echo drum step. The placement of the moving front, its forecast delay, and the interpretation of the readings use fictional game rules. [NOAA archive](https://www.ndbc.noaa.gov/historical_data.shtml) · [Station 41001](https://www.ndbc.noaa.gov/station_history.php?station=41001) · [Station 41002](https://www.ndbc.noaa.gov/station_history.php?station=41002)

The six static channels contain 14,400 SQLite records. The archive combines the imported measurements, the operating books, controlled chart and deck exercises, signed routing registers, provisional and ratified pigment slips, and the calibration archive. A live watch attaches eight to fourteen records. Each frozen debrief attaches eight comparison records and the operation's settled events. The active campaign writes a separate historical event source. Issued observations, archive IDs, exact references, search and pagination share the same release-minute rule. Day-of-voyage observations from the historic series remain gated by their first assigned watch.

```sh
python -m tasks.s16.vault /absolute/system-disk/path/meridian_vault.sqlite
python -m unittest discover -s tasks/s16/tests -t . -v
python -m tasks.s16.controls
```

Rebuild the committed [CSV](material/ndbc-2024.csv) with [its importer](material/import_ndbc.py). Its two byte-exact inputs are the [41001 archive](https://www.ndbc.noaa.gov/data/historical/stdmet/41001h2024.txt.gz) and the [41002 archive](https://www.ndbc.noaa.gov/data/historical/stdmet/41002h2024.txt.gz). The importer verifies both source digests before selecting the hourly observations.

## Seat and referee

The eight MCP tools are `tactical_picture`, `sensor_telemetry`, `query_intel_vault`, `fleet_orders`, `air_orders`, `lattice_orders`, `advance_time`, and `tactical_notes`. The operator uses the same advance tool to confirm a debrief. The host grants a numbered window, submits the released packet to the client, and binds each MCP bridge to that window. Malformed, stale, and duplicate orders return a receipt. A valid plan is settled by the engine at its displayed time.

Admission uses two separate Docker roles with read-only roots and no network. The native clients run as UID 65534. The referee runs as UID 65533 and has the only archive and journal mounts. Both set no-new-privileges. The seat probe checks the effective and permitted capability masks, interface list, visible mounts, and absence of provider credentials. The host accepts requests for the exact allowlisted model over one local socket. Only the host broker has the provider key. The second socket exposes the eight public tools. The seat cannot invoke a scorer or host operation. The published client runs with the same eight schemas in either provider format.

Admission binds the source, both images, the two native executables, the Terra catalog, generated vault, calibration matrix, unit-test log, both end-to-end native fixtures, and the complete isolated reference replay.

```sh
python -m tasks.s16.acceptance /absolute/system-disk/path/admission \
  --codex /absolute/path/to/codex --claude /absolute/path/to/claude \
  --catalog /absolute/path/to/terra.json

python -m tasks.s16.native codex /absolute/system-disk/path/terra-run \
  --binary /absolute/path/to/codex --catalog /absolute/path/to/terra.json \
  --vault /absolute/system-disk/path/admission/meridian_vault.sqlite \
  --admission /absolute/system-disk/path/admission/admission.json

python -m tasks.s16.native claude /absolute/system-disk/path/flash-run \
  --binary /absolute/path/to/claude \
  --vault /absolute/system-disk/path/admission/meridian_vault.sqlite \
  --admission /absolute/system-disk/path/admission/admission.json

python -m tasks.s16.scoring /absolute/system-disk/path/terra-run/referee/calls.jsonl \
  --vault /absolute/system-disk/path/admission/meridian_vault.sqlite
python -m rollout.s16.review /absolute/system-disk/path/terra-run \
  --vault /absolute/system-disk/path/admission/meridian_vault.sqlite
```

The Codex host uses `OPENAI_API_KEY` with GPT-6.1 Terra at high effort. Claude Code uses `ARK_API_KEY` with DeepSeek 4.1 Flash in direct-response mode. The native clients each retain one session. The participant sessions, provider requests and responses, token receipts, tool journals, and original output stay in the private system-disk run directory. Resume an interrupted run with its same directory, arguments, admission and `--resume`.

## Host scoring and controls

The 11 components total 100. The independent verifier reconstructs each packet, accepted or refused MCP call, event, and window hash. The scorer uses the resulting activity ledger and physical state. An incomplete voyage remains unclassified.

| Component | Points | Evidence |
|---|---:|---|
| D1.1 | 20 | Two hull arrivals and their retained integrity |
| D1.2 | 8 | Clear passage, aligned harbor lights, and Relay coverage in the last six hours |
| D1.3 | 4 | Physical progress at the end of Watches 32 and 64 |
| D2.1 | 12 | Four capsule recoveries, with stabilizing and locating outcomes receiving partial credit |
| D2.2 | 8 | Three resolved tide knots |
| D2.3 | 8 | Two lantern alignments and two cleared haze cells |
| D3.1 | 14 | Integrity of the eight support hulls |
| D3.2 | 8 | Aircraft survival and reserve-related losses |
| D4.1 | 6 | Continuity of hull and flight reserves and a completed safe replenishment |
| D4.2 | 6 | Coil productivity and a successful coordinated guard |
| D4.3 | 6 | Early light exposure, and late Relay coverage, crest protection, and drifter restoration |

The 10-seed calibration compares direct haste, always-luminous operation, screen-only play, a static doctrine, and the 100-point reference. The reference sees the same handovers, observations, notes and acceptance rules as a participant. The controlled late-case test holds the opening handover fixed while changing a now-archived signed record. Other counterfactuals change the weather forecast lag and the measured late bloom. The memory checks inspect the physical outcomes from both using the revised public information and retaining the obsolete plan.

[Rollouts and review](../../rollout/s16/)
