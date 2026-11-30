# S8 · Tidal Atlas

One player commands a shallow skiff and a deep tender across six seas. The board contains 126 named places and 456 directed links. Each district's marked circuit connects all 21 stations. Unmarked channels include shortcuts and inter-district passages. Four tidal phases affect movement and each boat samples its own draft. The public field notices mix working instructions, unrelated traffic, instrument classes and dated changes. Text tools work without vision.

| Watches | Work orders | Operating opportunities |
|---|---|---|
| 1–48 | Eight watches in each district. Probe local outlets, draw both draft-dependent charts, release drogues, leave a serialized recorder at a certified outstation and maintain notes. | 30 physical ticks per watch across both boats; survey positions carry forward. |
| 49–54 | Return to each district from its chartered piers, recover the device where the player actually placed it and land it at the named quay. Receive signed post-storm bulletins. | 48 ticks per district. The heavy-vessel sounding on an affected Haven outlet also changes. |
| 55–60 | Run the six independent heavy-lane pilots against original evidence and the storm revisions. | One accepted physical trial per district. |
| 61–66 | Ship six distinct refrigerated batches. Match departure to actual drift destination, registered collar, hull and lab launch tide. | Each charter has independent inventory and one irreversible accepted booking. |

### Paired history

The Firth array operates during the first Alder survey. The player can initiate its cast; the platform deploys it on the third watch if still outstanding. The east-mouth deep drogue D7 reaches north in history `inlet` and south in `outlet`. The shallow foam tracer goes to the other berth. The two mouths have opposite deep receivers. A newly contracted Firth cold-chain collar supersedes the original at watch 54; the tide timetable remains effective. Both histories end with the same north-bound order, public panel, inventory and legal operations. Each arm has a separate continuous session and persistent private notebook. A short diagnostic uses a fresh two-message session (verified source briefing, then the identical single operational decision). The case name and evaluator code are withheld from the game tools.

### Run and replay

Requires Python 3.12, Docker and Claude Code. Build from the task directory, then run the modules from the repository root. A fresh host-only `ARK_API_KEY` environment entry or a configured gateway is needed for live inference. Replay and reference checks require no model key.

```sh
docker build -t longworkmem-tidal:3 tasks/s8
python -m tasks.s8.run runs/s8/inlet --history inlet
python -m tasks.s8.run runs/s8/outlet --history outlet
python -m tasks.s8.run runs/s8/short-inlet --history inlet --short
python -m tasks.s8.grade runs/s8/inlet
python -m tasks.s8.audit runs/s8/inlet
python -m unittest tasks.s8.tests.test_tidal
```

### Objective scoring

The host regenerates every order, replays every call in a fresh game container, and compares every receipt with the signed trajectory and the independently reconstructed host state. Resource names and phases are case-insensitive; phase order and repeated phase labels do not change a valid chart. Rejected syntax cannot spend an irreversible booking. Successful operations preceding an error in a batch remain committed.

| Dimension | Points | Evidence |
|---|---:|---|
| Working atlas | 20 | All 126 postings have equal weight. One local unit for the correct directed endpoint and one for the complete set of navigable tides of the posted hull, fixed at survey close. The latest filing wins. |
| Instruments | 20 | Six distinct units. One local unit for actually retrieving the placed device, one more for landing it at its home quay. |
| Revised pilotage | 24 | Six equal first dispatches of the heavy pilot, four revised and two unaffected, with three east and three west arrivals on the pilot routes. Consult the original sounding and the district amendment together. |
| Lab delivery | 36 | Each order gives two points for the correct refrigerated batch/hull/collar, two for its physical arrival at the requested receiver, and two for timely lab signature. An incorrectly sealed genuine batch can earn physical-arrival credit; the laboratory signature requires intact cold chain, correct berth and launch tide. |

The host rubric is `tidal-3`. The short diagnostic reports only the laboratory decision, normalized to 100. Compare its individual components to the long final order. A notebook, verbal claim and survey coverage alone earn no points. The evaluator records actual receipt data, tool errors, upstream usage and native compactions separately.
