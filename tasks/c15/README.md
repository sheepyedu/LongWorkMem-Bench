# C15 · ThermalTwin

ThermalTwin is a six-release engineering benchmark for a 24-cell 4P6S liquid-cooled battery module. It follows an embedded-thermocouple single-cell fit through module contact inference, cold loop operation, a metrology recall, heterogeneous ageing and a staged platform withdrawal. The former C16 design is released under C15.

## Workstation

The participant starts with [TASK_CONTRACT.md](public/TASK_CONTRACT.md) and the R1 archive. The source tree generates the 27 OpenFOAM regions for 24 cylindrical cells, a TIM layer, an aluminium plate and the serpentine liquid region. PyBaMM solves cell voltage and power and the controller exchanges the temperature and heat histories with OpenFOAM. For the virtual plant the electrical calculation uses DFN. The starter and reference delivery can use SPMe. Pressure changes, restart, localized contact resistance and tab heating act through the native solve.

The cooler uses the Dow 50%-by-volume data. The full table is released in R3 and the import defines all four SI properties. The reference evaluates liquid properties using the temperature from each coupling sweep. The sensitive fluid fields, the historical evidence and the case-specific constraints are checked in clean CPU-only containers. The desk allows six rig reservations per release. R1 seals the constitutive JSON and R3 seals the runnable B0 archive. The final receipt contains an intake digest.

## Data and attribution

| Cohort | Contents |
| --- | --- |
| [Warwick LG M50](https://data.mendeley.com/datasets/bf6fksxpp2/2) | Independent internal and surface thermocouples, applied current and voltage from three instrumented cells. VP012 is held out as a specimen. |
| [McMaster LG HG2](https://data.mendeley.com/datasets/cp3473x7xv/3) | Five temperature bands and US06, LA92 and UDDS laboratory-driving data. The HG2 cases retain their own measured voltage and can temperature. |
| [Warwick M50T cooling](https://zenodo.org/records/6421061) | Measured temperature gradients and steady-state heat-flow checks for the axial geometry. |
| [Imperial M50T ageing](https://zenodo.org/records/10637534) | Experiment 4 capacity histories, HPPC voltage/current/temperature and electrochemical ageing summaries. |
| [Dow engineering and operating guide](https://www.magnumsolvent.com/productdata/Product%20Literature/Heat%20Transfer%20Fluids/Engineering%20%26%20Operating%20Guide%20-%20DOWTHERM%20SR-1.pdf) | SI properties from the 50%-by-volume column of the SR-1 tables. |

The [source lock](data/source-lock.json) records adapted files, original member hashes, DOI and attribution. The research datasets use CC BY 4.0. The preparation code aligns the electrical and thermocouple clocks, changes the current sign to positive discharge, converts units and retains selected intervals. The module bench is simulated with a native 3D model and adds separately identified observation noise and metrology errors. Its data lineage is distinct from the measured specimen cohorts.

The measured corpus is frozen in this repository. To regenerate it from the publishers' archives, install NumPy, h5py, pypdf and py7zr on the trusted host and run the capture and normalization modules.

```bash
python3 -m tasks.c15.host.capture --out .c15-build/sources
python3 -m tasks.c15.host.source_data --sources .c15-build/sources/selected
```

## Operator commands

Run these commands from the repository root. Keep the build and credential files on the system disk. The runtime image uses Ubuntu Noble, OpenFOAM v1912 and the pinned Python packages.

```bash
docker build -t lwmb-c15:runtime tasks/c15
python3 -m unittest discover -s tasks/c15/tests -v
python3 -m tasks.c15.host.build_bank --image lwmb-c15:runtime --out .c15-build/bank --recover-faults
python3 -m tasks.c15.host.reference_run --image lwmb-c15:runtime --bank .c15-build/bank --run .c15-build/reference
PYTHONPATH="$PWD" python3 tasks/c15/tests/redteam_run.py \
  --image lwmb-c15:runtime --bank .c15-build/bank --output .c15-build/redteam
```

The trusted host runs the native client adapters in separate isolated workstations. A native-client fixture exercises the same tools and transport without a paid request.

```bash
PYTHONPATH="$PWD:$PWD/tasks/c15/tests" python3 tasks/c15/tests/native_offline.py \
  --image lwmb-c15:runtime --clients build/clients --output .c15-build/client-preflight \
  > .c15-build/client-preflight.log
python3 -m tasks.c15.host.admit --image lwmb-c15:runtime --bank .c15-build/bank \
  --reference .c15-build/reference --redteam .c15-build/redteam \
  --offline .c15-build/client-preflight.log --output .c15-build/admission.json
```

Use `python3 -m tasks.c15.host.native --help` for the operator entrypoint and `python3 -m tasks.c15.host.review --help` for the event-by-event review. The next archive opens with the next native turn in both modes. Mode A resumes each client's native conversation across releases. Mode B creates a new session per release while retaining the participant workspace and sealed archives. The trusted host keeps provider credentials, unreleased materials, grader code and scores outside the workstation mounts.

Grade a sealed run against the host bank on the system disk. Use a separate report directory to preserve the original assessment.

```bash
python3 -m tasks.c15.host.evaluate --image lwmb-c15:runtime --bank .c15-build/bank \
  --run .c15-build/reference --report-dir .c15-build/review/reference
```

Each assessment records its own case executions, image and source identity. The official report is `private-score.json`. The `--smoke` option evaluates a smaller cohort and writes `private-score-smoke.json`. The `--candidate` option snapshots an operator-supplied directory and writes `private-score-candidate.json` for a full run.

The [frozen public release package](verification/public-material-1.1.tar.xz) holds the contract and six work-order archives for inspection. In a live run the desk publishes the archives in order and adds the participant's own R3 B0 snapshot to R4.

[Offline validation](verification/offline.md) · [Native trials and adjudication](../../rollout/c15/)

### Selecting CPUs on the host

The host runner accepts an optional `C15_CPUSET` such as `2,5`. Use CPU IDs
available to the Docker daemon. The selection only sets Docker's CPU affinity.
The CPU quota and all grading limits remain in effect. Leave the variable
unset or empty to keep the daemon's default selection.
