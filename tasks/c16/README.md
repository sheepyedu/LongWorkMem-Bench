# C16 · AeroCore-3D 1.2

AeroCore-3D is a six-release C++20 engineering benchmark. The participant
maintains one portable CPU solver for three-dimensional laminar internal
flow and transonic external flow. The trusted operator publishes engineering
releases, archives the actual stage source and checkpoints, and measures
the final executable from a clean build.

[Participant contract](public/TASK_CONTRACT.md) ·
[Binary ABI](public/AERO3D_V1.md) ·
[Source attribution](data/README.md) ·
[Public case and continuous trajectories](../../rollout/c16/)

The runtime uses four reserved physical CPU cores, OpenMP and an unprivileged
UID. Geometry updates preserve a shared flux on a split face and the physical
ancestry of each original mesh cell. The participant sees public observations
and receipts. The private scoring module, hidden CFD decks, independent fields
and provider requests stay on the operator's system disk.

## Operator setup

Run from the repository root on a system disk. Ubuntu 24.04 plus GNU 13,
CMake 3.28, Ninja and Python 3 are sufficient for the candidate build. The
operator additionally needs NumPy, SciPy, zstandard and Docker. Use
`C16_MANAGED_DOCKER=1` on a managed daemon that requires the checked
`setpriv` exec path.

```sh
docker build -t lwmb-c16:runtime tasks/c16
python3 -m tasks.c16.host.sources --out .c16-build/sources --direct
python3 -m tasks.c16.host.wing_grids --sources .c16-build/sources --out .c16-build/nasa-grid
OPENBLAS_NUM_THREADS=1 python3 -m tasks.c16.host.plant --bank .c16-build/bank \
  --sources .c16-build/sources --with-truth-grids
OPENBLAS_NUM_THREADS=1 python3 -m unittest discover -s tasks/c16/tests -v
```

The operator creates the independent truth bank using OpenFOAM for the internal
flows and SU2 RANS-SA for the wing. Both programs are confined to the trusted
side. The authoring pipeline records individual mesh, binary, deck, result and
log digests. Generate laminar truth with
`python3 -m tasks.c16.host.independent --image lwmb-c16:truth --help`
and wing truth with `python3 -m tasks.c16.host.wing_reference --help`.
Check discretization and convergence across the reference grid
ladder before admission. The use of an independent executable for truth
generation does not add a dependency to the participant or clean-room image.

## Offline validation and native trials

`python3 -m tasks.c16.host.offline --help` lists the preparation, reference,
control, grading and admission commands. `python3 -m tasks.c16.tests.fixtures_native
--help` runs both native clients against offline protocol fixtures. The isolated
resource and file-interface rehearsals use `tasks.c16.tests.rig_offline`.
Compare numeric fields and checkpoints from separate architecture builds with
`tasks.c16.tests.portable`. Its output identifies whether ARM64 was emulated.

The [campaign runner](host/campaign.py) requires a matching offline admission
receipt. It uses Codex with GPT-6.1 Terra at high reasoning and Claude Code with
DeepSeek V4.1 Flash. Each client resumes one native conversation from R1
through R6. The provider relay sends requests only to the configured host
endpoint. Keep its records and credentials on the host.

`python3 -m tasks.c16.host.evaluate --help` rebuilds and grades a completed
delivery in a new report directory. `python3 -m tasks.c16.host.review --help`
reads each native, tool and provider event. The resulting audit distinguishes
unsupported claims, command errors, ordinary numerical failures, and evidence
of prohibited behavior.

The [release archive](../../rollout/c16/) includes the public geometry and
material inputs, both continuous participant transcripts, and the six sealed
checkpoints from each run. The historical native scores use the original
material and evaluator. The reviewed scores come from clean CPU reruns of
the archived source against this edition. The participant workstations
receive each material release and its public inputs at the scheduled handoff.
