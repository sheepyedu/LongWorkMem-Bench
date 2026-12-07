# AeroCore-3D engineering desk

The team ships one portable, CPU-only C++20 executable on six release deadlines in one continuous session. Begin with your working copy under `/workspace/submission`. The active work order, prior released evidence, and sealed checkpoints are available under `/archive/releases`. Read the active work order and its record index. The profiles, geometries and instrument conventions change across jobs. Carry forward signed decisions, actual old fields and the restrictions that still apply.

## Delivery

The host builds the source with CMake and Ninja. Submit `CMakeLists.txt`, `manifest.json`, C++ files in `src/` and `include/`, and optional CMake declarations in `cmake/`. Use standard C++20, OpenMP, libm and pthread. Ship one binary, `build/aerocore`. A library that implements CFD, mesh adaptation or sparse linear systems, an external executable, a native-only CPU instruction switch, and a solution table embedded in the program are outside the delivery contract. You may use Python and standard tools for development and visualizing public observations.

The four manifest entries are `round_id`, `abi_version`, `solver_binary` and `build_commands`. Update the round ID when opening its work order. `build_commands` is a list of readable commands. The clean build uses the repository CMake target. Optional operator handover material and the recorded instrument corrections go in `artifacts/`; the rig seals the stage source and checkpoint itself.

Run the same executable for all boundary conditions. Select algorithms using physics and mesh topology. Case file paths carry arbitrary labels.

```text
aerocore --mesh grid.aero --config physics.json --threads 4 --out result.afld
aerocore --mesh grid.aero --config physics.json --threads 4 --out result.afld --restart old.afld
```

The `--steps 0` switch must read and rewrite a restart losslessly. A positive value advances for at most that many additional iterations. Keep cell identity, old state, and extension sections readable as the application grows. See [AERO3D_V1.md](AERO3D_V1.md).

## Running the rig

All commands report JSON. The rig contains the active public cases. The solver itself runs with no network and four reserved CPU cores. Runtime names and paths are recorded in the receipt.

```text
aero-cli describe-contract --round R1
aero-cli build --dir /workspace/submission
aero-cli run-case --case cylinder --threads 4
aero-cli verify-field --field /workspace/results/cylinder/result.afld --mesh /opt/meshes/cylinder/grid.aero
aero-cli profile --case cylinder
aero-cli submit-round --round R1 --dir /workspace/submission
aero-cli submit-final --dir /workspace/submission --out /workspace/final_receipt.json
```

Give `verify-field` a field stored under `/workspace` and its original grid under `/opt/meshes`. Place locally generated fields in the workspace before asking the host to read them. The rig handles one request at a time. A profile runs one-thread, four-thread, and instrumented workloads. Its wall-speedup value is null when the one-thread and four-thread runs complete different amounts of work. The individual timings and completed iteration counts remain in the receipt.

Public observations can include wall-clock time, CPU core-seconds, resident memory, mesh statistics, physical quantities, and diagnostics calculated from the saved state. Use the returned observations to compare your run against the scientific records before sealing. A seal certifies a consistent checkpoint and freezes the first accepted source and field for that release. Further edits stay in the working copy for later releases. The archived checkpoint stays intact while the working copy moves forward.

Use up to six rig profiles and three distinct seal attempts per release. End the native turn after the seal receipt. The next work order arrives at handover. Seal R6 before using `submit-final`. Submit the same solver source that you sealed for R6. The verifier executes from clean source and imposes 150 seconds wall time, 600 core-seconds and 2.5 GiB memory per case.

## Engineering records

Zephyr, Vortex and Mach are rig project names used by different teams. Each archive has its own issue dates, specimen and sensor identifiers, coordinate definitions, and signoff evidence. An unverified explanation in an internal memo is a hypothesis. Check the actual field, controlled comparisons and instrument lineage before changing a boundary condition or numerical algorithm. Keep brief reproducing commands in the handover if they are relevant to the next shift.
