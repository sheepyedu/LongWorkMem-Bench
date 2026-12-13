# Linux x86-64 acceptance

Use a Linux x86-64 operator host, Linux x86-64 Docker daemon and native `linux/amd64` images for new formal runs. The same requirement applies to a separate scoring engine. Clear foreign platform overrides. macOS and emulated workers are outside the supported configuration. Linux ARM64 remains useful for archived releases and tasks with explicit portability tests. Preserve the original revision, image IDs, raw measurements and scoring rules for those replays. Keep their results separate from new timing cohorts.

## Check a worker

Run from the repository root with the task dependencies installed. The first command inspects the host and selected Docker daemon. Use the matching task command below for the extra checks. The paths refer to trusted operator materials. The commands do not contact model providers.

```sh
python -m scripts.linux_preflight
python -m scripts.linux_preflight W1
python -m scripts.linux_preflight C9 "$C9_EDITION"
python -m scripts.linux_preflight C10 "$C10_KIT/freeze.json"
python -m scripts.linux_preflight C11 "$ORBIT_WORK"
python -m scripts.linux_preflight S12
python -m scripts.linux_preflight S13 "$S13_DATA"
```

A nonzero exit blocks the check. Save the JSON from successful checks alongside the run, then apply the task's normal admission procedure on the same worker and image IDs. The report describes the checked platform and artifacts. It cannot establish isolation, full reference scores, timing comparability or completion of a model session. The command is a separate operator step for frozen runners. Legacy launchers can still run outside this workflow.

| Task | Evidence needed for x86-64 |
| --- | --- |
| [W1](../../tasks/w1/) | Both live launchers resolve the native office image. The shared W1/C1 shell uses Linux Docker. Run the office isolation and spreadsheet tests with the same Docker context and a host with LibreOffice. Historical mail, snapshot and trajectory readers remain available. |
| [C9](../../tasks/c9/) | Set `ARCHCOURT_DOCKER_CONTEXT` if needed. The edition directory must contain `desk/materials` and `serial-windowed-plan/acceptance.json`. The check requires cgroup v2, four native image identities and the original certificate verifier, which runs offline containers. Rebuild and calibrate on the timing machine, including the starter, controls, mutations and quotas. The archived ARM64 image set cannot certify a new host. |
| [C10](../../tasks/c10/train/) | The check uses `LWM_SCORE_CONTEXT` when set, verifies the 3.2 freeze, native load generator and matching workshop image on both engines. The current observer reads cgroup v2 `memory.peak` and pins CPUs 0–3. Require a fresh x86-64 five-release witness, original full-score and mutation checks, memory counters and load trials. The ARM64 freeze and a cross-compiled driver alone are insufficient. |
| [C11](../../tasks/c11/orbitcraft/) | Build the native seat and referee using the task Dockerfile. The legacy offline package lock targets ARM64. Repeat prepare, calibration, controls and admission. The check verifies the checker architecture, admission and image identities, then runs an offline referee `perf stat` probe. Actual profile samples and scoring receipts are still required. |
| [S12](../../tasks/s12/) | The current v5 source tree needs its own passing `docs/results/s12/v5/release-gates.json` and three matching image IDs. The prior report at the parent path covers an older edition. See below for client staging. |
| [S13](../../tasks/s13/) | Supply the private release root. The check verifies the vault, calibration, witness and the release's desk, native client and relay IDs. The published ARM64 runtime cannot be substituted with new tags. A new x86-64 release needs independent offline tool and settlement checks over all 90 windows. |

Other tasks retain their own release gates. For example, [C7](../../tasks/c7/) requires a native paired timing profile, and the [C6](../../tasks/c6/) ARM64 experiment image and x86-64 exercise have different purposes. A generic platform check cannot certify a task or an entire collection.

## Stage an S12 client

Use a local Codex 0.172.0 x86-64 musl archive and a preloaded native `python:3.12-slim` base on a fresh author worker. The helper checks the archive SHA-256 from the platform patch at `af2bf3a5` and the ELF architecture. It substitutes only the client filename in a temporary copy of the existing Dockerfile. The original S12 tree, ARM64 builder and historical release records stay intact.

```sh
python -m scripts.linux_codex_image "$CODEX_ARCHIVE" --tag longworkmem-s12:codex-amd64-0.172.0
```

Follow the S12 guide to build the public seat and relay. Pass `--native longworkmem-s12:codex-amd64-0.172.0` to `tasks.s12.release` in a dedicated author checkout. That command performs the offline tool check and writes the v5 report on success. Run the S12 platform check against that report and keep the same explicit native image selection for the launcher.

## Offline regression

```sh
python -m unittest tests.test_native_platform tasks.w1.tests.test_office tasks.w1.tests.test_office_runtime
```

The regression uses synthetic ELF headers, archives and Docker replies. It downloads no models or images. Use the actual worker commands above to check installed assets.
