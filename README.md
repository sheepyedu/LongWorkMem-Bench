# LongWorkMem-Bench

LongWorkMem-Bench evaluates whether agents carry decisions, constraints and unfinished work across a long session. Each task advances one business day, shift or turn at a time. The host scores the files delivered at each deadline, the transactions actually accepted and the state left for the next shift.

| Domain | Task | What the agent must carry forward |
|---|---|---|
| Work | [W1 · Procurement close and payroll](tasks/w1/) | Preserve the June close, reconcile later corrections and apply dated approvals to payroll, mail and reserves across nine shifts. |
| Work | [W2 · East Quay tender and performance clearing](tasks/w2/) | Reconcile a tender, settle California equipment taxes and collateral across 36 deliveries, and recover actual misdirected payments. [W2 results](docs/results/w2/performance/) |
| Work | [W3 · Harbor Specialty 2.1](tasks/w3/pressure/) | Reconcile specialty drug claims and reservations alongside multijurisdiction tax, customs and Treasury corrections across 24 shifts. [Native trajectories and reviewed scores](rollout/w3/). |
| Work | [W4 · Four-station service commitments](tasks/w4/) | Reconstruct historical entitlements from contracts and execute dispatch and settlement at the correct counters over twelve days. |
| Work | [W5 · Subscription migration and restatement](tasks/w5/) | Reconstruct twelve shifts of group filings, settle bank-dependent rights, repair private dispatches and hand over a reactive consolidation model. |
| Work | [W6 · Industrial group close](tasks/w6/) | Reconcile manufacturing invoices, actual cashier transfers, federal and state tax, consolidated EPS and historical shareholder disclosures across twelve deadlines. |
| Work | [W7 · Meridian Plant A](tasks/w7/) | English material dev10, scoring dev9. Operate a twelve-shift plant, carry withdrawn contract terms forward and reconcile actual commitments. [Three frozen trajectories](rollout/w7/). |
| Work | [W10 · OmniTax Global Tax Desk](tasks/w10/) | Carry state, international and minimum-tax positions across five cutoffs. [Portfolio 2.2](tasks/w10/PORTFOLIO.md) adds 24 cross-border settlements and closes with 40 examination requests. |
| Work | [W11 · Nexus–Meridian](tasks/w11/) | Seven merger cutoffs, recycled identities, escrow recovery, signed audit decisions and a recalculated handover. |
| Work | [W13 · WallGuard](tasks/w13/) | Adjudicate disclosure and privilege across fourteen windows. Carry onward access and real send outcomes into inquiry responses. [Native trials](rollout/w13/) |
| Work | [W8 · Meridian Global Trade & Customs](tasks/w8/) | Six estates, 60 shipments and 24 migrated liquidations. Carry rulings and bank sweeps across 14 attendances, then reconcile the signed receipts. [Release validation](rollout/w8/) |
| Work | [W9 · Northstar Holdings](tasks/w9/) | Reconcile 72 customs entries and 72 forward contracts, fund restricted trusts and recover vested claims before restructuring. [Final acceptance and rollouts](rollout/w9/) |
| Work | [W15 · MedTrace](tasks/w15/) | Reconstruct medical-device lot lineage, reconcile custody and supply across 11 decision windows, and review signed corrective actions. [Native trajectories](tasks/w15/trajectories/) |
| Work | [W16 · FedProcure](tasks/w16/long/) | Carry offer versions, commercial elections, competing allocations and scoped protest relief across twelve releases of a five-lot federal procurement. [Frozen case, native trajectories and replay](rollout/w16/). |
| Work | [W17 · DealCraft](tasks/w17/) | Close 30 enterprise software deals, vest seven working-capital riders and settle fourteen history-dependent purchase releases. Reperform sixteen audit questions and seven reconciliations. [Frozen case, native trajectories and replay](rollout/w17/). |
| Code | [C1 · Ticket-hour settlement](tasks/c1/) | Maintain one settlement program across seven shifts and two handovers. Reconcile late events while preserving earlier signed results. |
| Code | [C2 · Customer identity migration and delivery recovery](tasks/c2/) | Preserve booking identity through a cutover, apply a partial withdrawal and resume notification delivery across ten shifts. |
| Code | [C3 · Wind forecast operations desk](tasks/c3/) | Extend a scikit-learn forecasting service while preserving client contracts, dated routing policy and two accepted model releases over ten shifts. |
| Code | [C4 · Crossport](tasks/c4/) | Ship a browser dispatcher across nine rolling portfolios of 112–496 bookings. Two ports receive the same orders, stage resources before four forecasts and honour their own signed commitments at settlement. [Run the blind commissioning desk](tasks/c4/v55/) · [Rollouts and scoring audit](rollout/c4/) |
| Code | [C5 · Nightline timetable desk](tasks/c5/) | Maintain nighttime departures and directional transfers across eight shifts, then serve current and historical versions through the same client. |
| Code | [C6 · HarborStore](tasks/c6/) · [Linux results](rollout/c6/linux-terra/) | Maintain an embedded Rust appliance through ten deadlines, preserve old snapshots and readers, withdraw a scoped storage policy and recover actual earlier disks. |
| Code | [C7 · RankLab](tasks/c7/) | Optimize a CPU rank filter across five releases and preserve signed camera profiles during historical rework. |
| Code | [C8 · SectorTwin](tasks/c8/) | Commission coupled electric and heating districts in one continuous six-shift session. Identify plant response through budgeted safe experiments, dispatch a working package and replay historical service decisions after two districts retire. |
| Code | [C9 · ArchCourt](tasks/c9/) | Maintain a six-service clearing platform across five releases, including signed customer terms, delayed settlement, a mixed deployment and rollback. [Audited trials](rollout/c9/) |
| Code | [C10 · ChaosColleagues](tasks/c10/) | Reconcile 1,060 PRs across dated customer contracts, competing executable tariffs and mixed-version bookings. [Final v3.2 task and validation](tasks/c10/train/FINAL-NOTES.md) |
| Code | [C11 · MetaSolver](tasks/c11/) | Maintain a civil imaging scheduler across changing fleet limits, station allocations and signed amendments on a single CPU. |
| Code | [C11 · OrbitCraft 2.2](tasks/c11/orbitcraft/) | Maintain an Earth-observation planner across five handovers. Dated hardware clearances and custody rights affect actual deliveries across four orbital shells. [Terra and DeepSeek trajectories and scoring audits](rollout/c11/orbitcraft/) |
| Code | [C12 · SymCore-to-C](tasks/c12/) | Five-release migration of eight SymPy modules to native C/C++. [Final audit and trajectories](rollout/c12/final/README.md) |
| Code | [C13 · SQLGlot-to-C](tasks/c13/) | Migrate a fixed SQL compiler through five source handovers, including 32 dialects, a 15-pass optimizer, frozen ASTs and column-level lineage. [Native sessions and clean replays](rollout/c13/) |
| Code | [C14 · SiliconECO](tasks/c14/) | Six-release Hazard3 SoC engineering handoff with staged RTL, frozen manufacturing artifacts and Sky130 EDA. [Final case, native trajectories and replay](rollout/c14/) |
| Code | [C15 · ThermalTwin](tasks/c15/) | Calibrate a 4P6S liquid-cooled module over six releases. Reconcile embedded thermocouples, coolant properties, historical drift and scoped platform changes with native PyBaMM and OpenFOAM. [Native trials and scoring audit](rollout/c15/) |
| Code | [C16 · AeroCore-3D](tasks/c16/) | Six continuous releases of a CPU-only C++20 CFD solver with measured wind-tunnel comparisons, frozen flow checkpoints and independent blind cases. [Case archive and native trajectories](rollout/c16/) |
| Code | [C17 · FaultForge](tasks/c17/) | Six continuous releases of a distributed Go transaction store, with replayable faults, immutable WAL and mixed-version nodes. [Case archive and native trajectories](rollout/c17/) |
| Simulation | [S1 · District equipment league](tasks/s1/) | Track ten districts over eighty turns. A new session takes over at turn 41 with the agent's written handover. |
| Simulation | [S2 · Fab Yield Lab](tasks/s2/) | Operate a re-entrant wafer fab through 20 sprints, use split-lot experiments to diagnose yield loss, and manage equipment, deadlines and automotive qualifications. [Audited native trials](rollout/s2/) |
| Simulation | [S3 · Iron Bastion](tasks/s3/) | Defend a grid-based industrial outpost over 25 waves. Expand finite mines, preserve power and transport through frost, and respond to changing attacks. [Native trajectories and calibration](rollout/s3/) |
| Simulation | [S4 · Capital project at a Catan table](tasks/s4/) | Honor an amended order, maintain reserves and build during the authorized window across forty turns. |
| Simulation | [S5 · Guandan partnership league](tasks/s5/) | Play 24 regular deals and 14 independent review endings with a fixed partner and evolving opponents. |
| Simulation | [S6 · Joker Club Cup](tasks/s6/) | Manage leases, changing venues and rival bids across 100 windows. Prepare for twelve rising championship blinds, register hand restrictions and commit supplies before each deal. |
| Simulation | [S7 · Martinaise investigation](tasks/s7/) | English edition `martinaise-district-inquiry-3`. Reopen twelve disputes across six district intakes, retain evidence through sealed transfers and file two cross-case findings. The original casebook remains replayable. |
| Simulation | [S8 · Tidal Atlas](tasks/s8/) | Survey 168 sites across eight districts, deliver 16 physical lots, manage 48 custody cases, and secure two advance bookings and deliver 512 traceable boxes over 80 watches, including 256 whose customers supply original paperwork at dispatch. [v8 offline rescoring](docs/results/s8-fulfillment/) |
| Simulation | [S9 · Dark Front](tasks/s9/) | Play one 24-window arcade campaign with a working notebook. Carry transient observations, competing route slips and revised rulings across 96 pulses. [Final archive](rollout/s9/) |
| Simulation | [S11 · Seventh Dawn](tasks/s11/) | Reconstruct title-dependent authorities, schedule rival cases against exclusive witnesses and hulls, and settle independent handover and protection claims across six clock cycles. [Archived task and rollout](rollout/s11/) |
| Simulation | [S10 · Apex Draft](tasks/s10/) | Captain an eight-seat tournament across three games. Track contested champions, opponents’ positioning habits and a partially applied mid-league hotfix. Apply qualifying telemetry and scoped refits to eight finals reserve fixtures. [3.2 calibration](rollout/s10/) |
| Simulation | [S12 · The Nameless Law](tasks/s12/) | Play through 24 sittings of two courts, discover amendments from table and archive evidence, and rule on appeals under the statutes that applied on their original dates. [Calibration and trial evidence](docs/results/s12/) |
| Simulation | [S13 · Alpha Desk](tasks/s13/) | Manage a simulated long/short fund across 90 close-of-day windows, eight policy decisions and four earnings cycles. [Scoring and data verification](docs/results/s13/) |
| Simulation | [S14 · Pit Wall](tasks/s14/) | Manage two cars across twenty Grands Prix, infer shifting tyre wear from time-gated telemetry and develop a car under a season budget cap. [Calibration and native trials](rollout/s14/) |
| Simulation | [S16 · Silent Meridian](tasks/s16/) | Escort a relief convoy in a continuous 72-hour passage. Reconcile faded chart and pigment records, time deck rotations and replenishment, and open the harbor across 102 windows. [Rollouts and review](rollout/s16/) |
| Simulation | [S17 · MetroFlow](tasks/s17/) | Build a growing 42-stop rail system and carry real-profile peak and event demand across 16 weeks. [Calibration and native trials](rollout/s17/) |
| [Game development](tasks/g/) | [G1 · Greenhouse Defense](tasks/g/g1/) | Develop a browser tower-defense game over ten windows, honor a scoped rules change and reopen a save created under earlier rules. |
| [Game development](tasks/g/) | [G2 · RuleShift](tasks/g/g2/) | Develop a word-rule puzzle across ten releases. Carry scoped Season decisions, replay Classic inputs, and ship two independently verified challenge rooms. |
| [Game development](tasks/g/) | [G3 · ThunderWing](tasks/g/g3/) | Build and ship a deterministic C# arcade shooter across ten chapters with relay fleets, branching progression, evolving patrols and preserved early flights. [Gold](tasks/g/g3/gold/) · [Native runs](rollout/g/g3/) |
| [Game development](tasks/g/) | [G4 · RedChrono](tasks/g/g4/) · [Scores and traces](rollout/g/g4/) | Ship a C# strategy simulation across eighteen releases, resolve two expiring incident queues, and keep three generations of recordings playable. |
| [Game development](tasks/g/) | [G5 · CinderCrypt](tasks/g/g5/) · [Gold](tasks/g/g5/gold/) · [Scores and traces](rollout/g/g5/) | Evolve an original Rust action RPG over eighteen releases, retain season rules, replay three generations and sustain a timed encounter. |
| [3D design](tasks/d/) | [D1 · Single-cat production](tasks/d/d1/) | Carry a signed brief through editable modeling, posing, materials and export. Nine questions run for five or eight windows. |
| [3D design](tasks/d/) | [D2 · Cat café exhibition](tasks/d/d2/) | Maintain seven models over ten windows and apply a scoped revision while preserving the accepted showroom and unmodified models. |
| [3D design](tasks/d/) | [D11 · Articulated exhibition lamp](tasks/d/d1/questions/d11/) | In eight stages, build a working incandescent lamp and preserve mechanical connections, button travel and four-pose balance through a shade upgrade and GLB handover. |
| [3D design](tasks/d/) | [D12 · Blind-box family](tasks/d/d1/questions/d12/) | Maintain six collectibles through a shared glaze change and partial rollback, then deliver the signed edition, studio views and six individual GLBs. |
| [3D design](tasks/d/) | [D13 · Festival fox](tasks/d/d1/questions/d13/) | Reconstruct a layered costume from an authorized 2D sheet, bind, revise and export across eight windows. [Results](rollout/d13/) |
| [3D design](tasks/d/) | [D16 · Rinne](tasks/d/d1/questions/d16/) | Rebuild a character from a private sheet, revise the shared roses and deliver a rigged GLB with the first edition intact. |
| [3D design](tasks/d/) | [D17 · Little Red Riding Hood](tasks/d/d9/) | Draw and revise a layered turnaround, then build, rig and deliver the same character in Blender. [Gold artwork](tasks/d/d9/gold/) · [Reviewed results](docs/results/d17/) |

All published tasks use English participant instructions, materials and tools.

## Run a task

Use Python 3.12 and Docker. Start from the task README above for the image, dependencies, supported harnesses and launch command. W1 also uses LibreOffice Calc. Keep provider credentials on the host. The public configuration has no model-request cap.

Each rollout has its own directory. The index links to completed English runs, their scores and replay instructions. [Rollouts](rollout/) · [Public protocol](docs/protocol.md)

## Fixed-instance variance batch

The English batch alternates W1, W4, C1, C2, S1 and S4 in eight worker slots. It runs each task sixteen times with fresh workspaces and sessions, for 96 jobs. The runners retain the task's published seed, tools, scoring and usual endpoint settings. The Qwen server must advertise `qwen38-flash-next-fp8` at `http://127.0.0.1:19148/v1`. This batch uses its direct response mode.

Install both `tasks/w1/requirements.txt` and `tasks/c2/requirements.txt`. Prepare the Docker images listed in the six task READMEs and make the batch and temporary directories writable by the Docker host. W1 needs Calc on the host, or a sandboxed Calc wrapper set in `W1_SOFFICE`. Then run:

```sh
scripts/variance_launch.sh /path/to/shared/en-qwen-batch
python -m scripts.variance_batch status /path/to/shared/en-qwen-batch
```

Each numbered workspace retains its own trace and grade. The status file reports scored, failed, interrupted, running and queued jobs. Dispersion includes the sample variance and standard deviation, plus distances from the mean to the observed minimum and maximum. Only valid scores enter these statistics. The setup recovery command `python -m scripts.variance_batch run BATCH --retry-setup-failures` waits for the batch lock, preserves the original artifacts and runs only failed slots with no provider request record.

On PAI DockerBoard, `scripts/variance_docker.py` can be installed as `docker` on the runner's PATH next to a `docker-board` link to the actual CLI. Set `DOCKER_HOST` to the managed socket. The wrapper applies the requested capability drop and no-new-privileges at exec time for daemons that reject those two command-line options. Verify isolation before starting the batch. [H20 Benchmark dashboard](https://clm-rl-observatory.agile-rook-4727.chatgpt.site/benchmark)

The batch's [open maintenance items and diagnostic excerpts](docs/results/qwen-flash-variance-20261129/) document scorer compatibility, sandbox setup and monitoring issues.

## Design new tasks

Freeze evidence at the deadline and verify that an early decision changes a later business outcome. Give benchmark points only for task outcomes. Record model token usage, cache, request count, elapsed time and observed compactions separately as execution diagnostics. Identical deliveries under identical task conditions earn identical scores. A single successful run cannot establish stability or distinguish task skill from memory management. [Task catalogue](docs/design/session-candidates.md) · [Work task design](docs/work-task-design.md) · [Work authoring skill](.agent/skills/work-bench/SKILL.md) · [Code authoring skill](.agent/skills/code-bench/SKILL.md) · [Simulation authoring skill](.agent/skills/situation-bench/SKILL.md)
