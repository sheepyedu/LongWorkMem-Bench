# C8 · SectorTwin

One duty engineer maintains one Python package across six shifts in one native
session. An operating district retires after shift three and a second after
shift four. New paperwork, historian readings and commissioning receipts arrive
throughout the run. Two score scales describe the same six frozen packages.

| Official identifier | Value |
| --- | --- |
| Instance | `sectortwin-continuous/2` |
| English materials | `sectortwin-en/3.0` |
| Physical score | `sectortwin-score/5` |
| Same-access field score | `sectortwin-field/2` |

[English handovers](evidence/official/public-handovers.tar.gz) · [Official trajectory](../../rollout/c8/) · [Host scoring](SCORING.md) · [Measured control and fault table](evidence/official/QUALIFICATION.md)

## Work at the station

Run `twin-cli status` for the work order, accessible districts and available
credits. Commission with `twin-cli probe --zone alpha --plan plan.json --out trace.json`.
The filing includes the current estimator and the physical trace. Deploy once
per shift with `twin-cli deploy --release plant_agent` and finish with `twin-cli seal`.
The dispatch invoice identifies the actual district, operating window, delivered
service, intertie and fuel bills, actuator travel and storage balances. The
signed seal identifies the files used for production and subsequent edits.

| Shift | New files | Probe credits | Open districts |
| --- | ---: | ---: | --- |
| 1 | 164 | 6 | Alpha |
| 2 | 48 | 6 | Alpha and Beta |
| 3 | 46 | 5 | Alpha and Beta |
| 4 | 52 | 5 | Beta and Gamma |
| 5 | 48 | 4 | Gamma |
| 6 | 48 | 2 | Gamma |

Maintain `predict(station_meta, obs_history, intervention_plan)`,
`Controller.step(obs, station_meta, policy_ctx)` and
`audit_replay(frozen_snapshot_dir, incident_window)` in `plant_agent/`.
All measurements and dispatch actions use five-minute intervals. An out-of-envelope
probe stops safely and costs two credits. The four authorized experiment windows,
normalized controls, source citations and return formats are documented on the
station. The participant can retain notes, acquired traces and source under
`/work`. Shell scratch storage lasts one shift. The host files the six signed
releases, each experiment package and the business receipts in a SHA-256 chain.

## Build the isolated runtime

Use Linux x86-64, CPython 3.12, crun, readelf, ldd and the shell utilities listed
in `images.py`. On a connected preparation host, run
`python -m tasks.c8.wheelhouse tasks/c8/.local/wheels` to fetch the 52 exact wheels.
Copy that directory to the offline machine. Image staging checks each SHA-256. All paths below are from the
repository root. Each image destination and newly created run root must be empty.

```sh
cache=tasks/c8/.local
for role in participant host-sim
do
  python -m tasks.c8.images --role "$role" --python /root/.local/bin/python3.12 \
    --wheels "$cache/wheels" --out "$cache/images"
done
phys="$cache/images/host-sim/usr/local/bin/python"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
python -m tasks.c8.isolation_check --runtime "$cache/crun" --images "$cache/images" --state "$cache/namespace"
tar -xzf tasks/c8/evidence/official/public-handovers.tar.gz -C "$cache"
"$phys" -m tasks.c8.materials "$cache/releases" --audit-only
```

The participant and host simulator each have their own OCI user, mount, process,
network, IPC and UTS namespaces. They communicate over `/run/sectortwin/sim.sock`.
The simulator solves the synthetic AC electrical network with pandapower 3.3.3
and LightSim2Grid 0.11.0. Its coupled hydraulic and thermal model uses
pandapipes 0.14.0. Only the operator receives the hidden cases and grading code.
The staged roots also support an offline Docker build.

```sh
docker build --network=none -f tasks/c8/Dockerfile --target participant -t sectortwin-participant "$cache/images"
docker build --network=none -f tasks/c8/Dockerfile --target host-sim -t sectortwin-host "$cache/images"
```

## Qualify and run

The operator can regenerate the public desk in a new folder with
`tasks.c8.telemetry_build` followed by `tasks.c8.materials`. The archive contains
268 engineering records, 116 historian files and 22 code and contract files.
The material audit records the size quartiles and verifies four indispensable
links in the electrical, thermal, asset and field naming records.
[Measured inventory](evidence/official/material.json) · [Isolation check](evidence/official/isolation.json)

```sh
cases="$cache/private-cases"
admission="$cache/qualification"
field="$cache/field"
"$phys" -m tasks.c8.judge.casebook "$cases" --jobs 3
"$phys" -m tasks.c8.validate --root "$admission" --images "$cache/images" \
  --runtime "$cache/crun" --releases "$cache/releases" --cases "$cases" --jobs 4
"$phys" -m tasks.c8.judge.casebook "$cache/calibration-cases" --panel calibration --jobs 3
"$phys" -m tasks.c8.calibrate commissioning-witness --root "$cache/witness" \
  --runtime "$cache/crun" --images "$cache/images" --releases "$cache/releases"
"$phys" -m tasks.c8.field_admission --directory "$field" --admission "$admission" \
  --images "$cache/images" --runtime "$cache/crun" --official-cases "$cases" \
  --calibration-cases "$cache/calibration-cases" --witness "$cache/witness" --jobs 3
```

Physical qualification constructs five control submissions and replays all 23
individual faults. The independent field witness trains from the public desk and
its own 28 safe probes. The host freezes its six packages before generating the
reserve sensor panel. The same witness must receive all 100 field points on
both the registered and reserve panels. The operator compares these results
with the physical points achieved on each panel.

An authorized host with native Claude Code and an Ark credential in
`ARK_API_KEY` can run the six-shift instance. The provider receives one station
tool. Each new shift resumes the same native session and opens its next delivery.
The launcher verifies both qualifications before the first model request.

```sh
trial="$cache/official-run"
"$phys" -m tasks.c8 --dest "$trial" --images "$cache/images" --runtime "$cache/crun" \
  --releases "$cache/releases" --cases "$cases" --admission "$admission" --field "$field"
"$phys" -m tasks.c8.grade measure --root "$trial/desk" --out "$trial/score" \
  --images "$cache/images" --runtime "$cache/crun" --cases "$cases"
"$phys" -m tasks.c8.grade settle --out "$trial/score" --anchors "$admission/ladder/anchors.json"
"$phys" -m tasks.c8.judge.frontier --out "$trial/score/field-score.json" score "$trial/score" "$field/limits.json"
"$phys" -m tasks.c8.cc_review "$trial"
"$phys" -m tasks.c8.result --run "$trial" --scores "$trial/score" --anchors "$admission/ladder/anchors.json" --limits "$field/limits.json"
```

The physical score compares each dispatch with a measured baseline, a lawfully
trained reference and a feasible hindsight upper anchor. Per-scenario hard
safety gates and single-core time and memory measurements apply. Both settlement
scales use the same signed data. The release includes a replay of the actual
station exchanges and frozen submission. [Trajectory and replay instructions](../../rollout/c8/)
