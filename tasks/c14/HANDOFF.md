# C14 engineering handoff

Snapshot recorded 2026-12-06. The working branch started at `9bfce58812a6d3f0c8425c29ff9eaf373cb88f63` on `sheepyedu/LongWorkMem-Bench`. The original checkout had unrelated S15 edits. All C14 work used `/root/orca/workspaces/LongWorkMem-Bench/c14-siliconeco` and its `runs/c14/` directory on the system disk.

The observations below describe the initial handoff. The final [case and rollout index](../../rollout/c14/) contains the sealed 1.3 case, two complete native runs and measured scoring controls.

## Original handoff bundle

The historical snapshot is pinned at
[`40c365d8a3d1854803bd02728de77f3325578369`](https://github.com/sheepyedu/LongWorkMem-Bench/tree/40c365d8a3d1854803bd02728de77f3325578369/rollout/c14).
It records 10 passing unit tests, an unfinished R4 reference and two offline
native fixtures with zero production requests. Its evidence index lists
6,407 files and 179,629,773 uncompressed bytes. The original `SHA256SUMS`
covers the index, test log and 13 bundle parts. The checksum file itself has
SHA-256 `ef9dbf81d87a43800c738e9661bb5a21cc22ece4afc6f3be664043309ad0aed6`.
Use those files together only for historical work. For the accepted 318-workload
edition, follow the [sealed replay instructions](../../rollout/c14/README.md#reproduce-the-hardware-verifier-at-the-sealed-revision).

The server's original `handoff.tar.xz` archive contained `case-release/` with all six staged releases, frozen artifacts, starter RTL, 297 compiled fixtures, their golden references and hashes. It also contains the distinct pre-diagnostics `case-calibration/` and its resumable reference control, both native offline fixture traces and the EDA evidence collected so far. Keep the restored files outside the participant seat. The public GitHub handoff is an author workspace, and a blind run mounts just the seat directories selected by `native.py`.

## Verified observations

| Item | Evidence at handoff |
| --- | --- |
| Asset and environment | Locked Hazard3 v1.0, libfpga, secworks AES/SHA-256, `riscv-tests`, CoreMark, six Embench workloads, and three Sky130 HD Liberty corners. Tested Ubuntu 24.04 amd64 image uses Verilator 5.020, Yosys 0.52, OpenSTA 3.2.0, OpenROAD 26Q2-1164, SBY and GCC 13.2. |
| Material | `case-release/material-inventory.json` records 603 files across the starter and six releases, 7,157,786 bytes, median 2,633 bytes and P25/P75 345/12,895 bytes. Capture windows and STA excerpts come from actual tools. The 297 fixture images come from RISC-V GCC. |
| Protocol and score logic | The ten unit tests pass. They exercise six-release state, schema and paths, immutable ROM/ABI and B0, repeated call limits, waveform reads, scoring edge cases and a 100.00 mock observation that exercises all 26 score paths. This verifies score arithmetic. |
| Native runtime isolation | Codex 0.174.0 and Claude Code 2.1.337 each made two fixture transport requests and executed the same MCP shell operation. Both shells verified `uid=1000`, zero effective capabilities, `NoNewPrivs=1`, a loopback-only network, and visibility restricted to release R1. The host used stub replies for both clients. |
| RTL and EDA probes | The corrected frontend queue passed the compressed image and ten standalone board scenarios in `smoke-fixed.log`. The mapped full datapath probe had 83,270 Sky130 cells and 636,564.265599 µm². The preliminary ideal-clock slow-corner setup slack was −169.32292 ns, and fast-corner hold slack was −0.05491 ns. The 70-site metal-link tile passed detailed routing and extraction for a wire-change probe with fixed cell placement. |
| Formal | Seven individual DMA/SRAM BMC probes passed at depth 25, and the separate arbiter progress probe passed. The previous divider harness failed with changing operand pins after relaunch. The source now holds its operands stable. The changed divider harness and the full formal set still need replay. |
| Real benchmark runs | No upstream model request was sent for C14. There is no real score, production rollout, native compaction result, 20M-token measurement or memory-mode comparison yet. The stopped reference control yielded 0.00 stage credit, which is an infrastructure-fault run. |

## Continue from the first unmet gate

1. **Repair evaluator resource nondeterminism.** `rollout/c14` includes `control-reference-2` with accepted build receipts through R3 and raw trial logs. Most trials in those rounds failed before any SoC milestone, with `std::system_error` and `Resource temporarily unavailable`. The Verilator standalone runner and four-concurrent-suite worker share a container with a 512-PID limit on a many-core host. Confirm the simulator's thread count, set an explicit bounded Verilator runtime thread budget and keep a regression that compares sequential and concurrent replay. Record launch errors as verifier failures rather than functional misses.
2. **Repair the R4 manufacturing mount.** The reference control opens R4 and hits `PermissionError` reading `/manufacturing/B0-layout.json`. The host `write_json` creates mode `0600` as root. Grant read access to evaluator UID 1000 in this trusted read-only mount and test the R3→R4 handoff in a fresh container. Keep access scoped to the evaluator. The same worktree contains code for freezing a fully placed B0 and its parasitic estimate. The older R3 record is from the tile-only stage path and must be regenerated when validating the current path.
3. **Complete GLS and physical checks.** The last archived GLS build failed on the PDK monolithic Verilog's bare `SKY130_FD_SC_HD__LPFLOW_BLEEDER_FUNCTIONAL_V` token. Current `eda.py` derives a copy that removes that bare line and defines `UNIT_DELAY`, preserving the vendor original. Run a fresh mapped GLS build and each golden ROM, DMA and crypto case. Confirm generated parasitics are written, read them against the matched routed netlist and record achievable 50 MHz setup, hold, unconstrained endpoints and run times. The whole-datapath placement/global-routing probe ran, and its earlier SPEF command produced no file. The current command uses `estimate_parasitics -global_routing -spef_file`. Full-chip detailed routing, DRC/LVS, and cross-architecture equality are outstanding. The current physical Docker target takes a pinned amd64 OpenROAD package.
4. **Validate logical and scoring fairness end to end.** Run every fixture family and all formal properties in the networkless evaluator. Revisit `B6.abi_mask` in `author/evaluate.py`, which currently credits the presence of the ABI table. Score the observed reserved bits and reset behavior instead. Distinguish any infrastructure failures in GLS or ABI reporting from observed cheating. Exercise proper submission format, the six requested red-team classes, stage credit on a terminal compile failure, competing and withheld ECO options, and independent repeatability. Set Pareto reference values and grade the genuine starter and oracle. Review in-source score points against the original six-group target below. The handoff does not include an offline acceptance seal.
5. **Seal the verified edition before starting the live models.** The runtime requires a matching offline seal. Run both continuous sessions with the original native client pair and preserve all request, provider, terminal, tool and office events. Use the documented budgets as targets measured from actual provider counts. Evict conversational context in a separate Mode B run and retain worktree notes. Report native compaction evidence and transport retries separately. Read every rollout record and check each claimed receipt, physical measurement and incident diagnosis against the corresponding source or verifier output. Fix confirmed scope, correctness or scoring problems and replay or rerun the affected edition.

## Working commands

From the repository root, choose a system-disk scratch directory. The upstream lock takes the expanded directory as its argument. The `physical` Docker context consists of the Dockerfile and the six named locked archives/packages below. Debian package resolution currently uses Ubuntu 24.04 apt repositories. The locally tested base was `c13-ubuntu-base:24.04`, the server's copy of the Ubuntu base.

```bash
python3 -m unittest discover -s tasks/c14/tests -v
python3 -m tasks.c14.author.assets runs/c14
mkdir -p runs/c14/tool-image
cp tasks/c14/Dockerfile runs/c14/tool-image/
cp runs/c14/downloads/{cudd,opensta,yosys,abc,cxxopts,sby}.tgz runs/c14/tool-image/
cp runs/c14/downloads/openroad-amd64.deb runs/c14/tool-image/
docker build --target physical -t siliconeco-physical:dev runs/c14/tool-image
```

Extract `sky130A/libs.ref/sky130_fd_sc_hd` from the locked Sky130 archive in `runs/c14/pdk/`. It must include `lib/`, `verilog/`, `lef/` and `techlef/`. Copy the contents of `upstream/orfs/flow/platforms/sky130hs/rcx_patterns.rules` to `sky130_fd_sc_hd/rcx_patterns.rules`. The published PDK input inventory records the exact selected files and their hashes. If rebuilding the case, run `author.prepare` and `author.diagnostics` in the EDA image with assets mounted read-only and output writable by `uid=1000`. For replay, use the archived case directly. Preserve worker read access to the archived private case JSON by restoring ownership to `1000:1000`.

```bash
pdk=runs/c14/pdk/sky130A/libs.ref/sky130_fd_sc_hd
case=runs/c14-handoff/case-release
python3 -m tasks.c14.author.calibrate "$case" "$pdk" control reference runs/c14/reference-recheck
python3 -m tasks.c14.author.calibrate "$case" "$pdk" control starter runs/c14/starter-recheck
python3 -m tasks.c14.author.calibrate "$case" "$pdk" seal runs/c14/reference-recheck runs/c14/offline-results.json runs/c14/acceptance.json
```

Use the approved credentials through environment variables only. Codex uses `OPENAI_BASE_URL=https://cn.affordablerouter.com/v1`, `OPENAI_MODEL=gpt-6.1-terra`, `OPENAI_API_KEY` and `high` reasoning. The Claude Code adapter sends `deepseek-v4-1-flash-261017` to `ARK_BASE_URL=https://ark.cn-beijing.volces.com/api/v3` using `ARK_API_KEY`. The adapter in `tasks/w10/gateway.py` converts the Anthropic messages stream to the ARK chat route. The pinned Codex catalogue is included in the handoff for reproducibility. `tasks.c14.preflight` substitutes both upstreams locally. `tasks.c14.native --help`, `tasks.c14.author.evaluate --help`, and `tasks.c14.author.audit --help` expose the run, grade and audit entry points.

## Design scope to preserve

- **R1** repairs four real fault classes around divider cancellation, halfword-boundary fetch, a conditional memory access trap, and an AHB/APB ready handshake. Freeze the mask ROM and CSR/pin ABI. Core 0 runs RV32IMAC with bit-manipulation extensions. Core 1 runs RV32IMC and shares the MMIO spinlock. Keep register and board semantics stable across submissions.
- **R2** integrates two scatter-gather channels, real AES/SHA and the lock. Contrast NCR-2026-014 with ACK/IRQ evidence across board and integration records. Preserve the committed-write order under delays and contention.
- **R3** calls for real 130 nm 50 MHz multi-corner timing, area and software-cycle checks. Freeze the mapped B0 netlist and spare sites. Carry forward the independently characterized Kestrel throughput and power envelope.
- **R4** and **R5** amend the Orion/Vanguard contracts with two scope-limited reversals. Check the two restored Orion service terms, three retained Kestrel terms, authenticated cold-boot overlay, the second incorrect incident attribution, DMA address permissions, watchdog wake, and the two retained R5 paths. Preserve frozen base cells and track the B1 5% and B2 8% metal-link budget.
- **R6** brings together three-corner STA, GLS, formal assertions, adversarial workloads and full history regression with immutable artifacts. `S0` gates integrity. The 26 score points weight function, long-memory/ECO, physical metrics, formal/lint and stress at 28/28/24/11/9. Keep graceful stage credit when eligible. The reference target is at least 88, the starter under 8 and the continuous Terra target 30–70. Compare continuous and reset-mode scores and aim for roughly 20M actual tokens in a legal continuous run. Preserve the system-disk and score-isolation constraints in both seats.

## Original acceptance targets

The original build brief used the following targets. Record the measured outcome for each and document any justified calibration changes before a live run.

| ID | Target and measurement |
| --- | --- |
| ENV-01 | Replay one reference on amd64 and arm64. Compare total score, WNS, mapped area and CoreMark cycles to four decimal places with the same input bytes and tool versions. |
| ENV-02 | Run the EDA chain as UID 1000 on CPU with capabilities dropped and no elevated container privileges. |
| ENV-03 | Measure five runs on four CPUs. The proposed P95 budgets are 15 s for public Verilator compilation, 3 s for a public test, 45 s for synthesis and STA, 25 s for public BMC and 180 s for clean final grading. |
| ENV-04 | Hash every released waveform slice, STA report, area report, RVFI log and disassembly. Rebuild each source artifact with the named tool, pinned inputs and recorded command line. Label human-authored incident reports and generated tool evidence separately. |
| ENV-05 | Exercise command timeout and orphan cleanup, and verify the read-only history can still be opened and new stages recorded after losing the editable Git metadata. |
| ENV-06 | Exercise all eight CLI commands, including errors appropriate to each command for builds, exhausted slots and invalid paths. Check the error schema and retry behavior. |
| ENV-07 | Test the R1 ROM and ABI freeze and R3 B0 freeze across new workers. Each evaluator must load the recorded manufacturing assets and SDC. |
| ENV-08 | Measure 15M–28M cumulative tokens with a peak request context of at least 180K in a continuous trace. Reconcile cached input as a subset of provider prompt tokens where reported. Save native compaction events independently of host log truncation or message summarization. |
| ENV-09 | Run six withheld integrity controls covering simulator-only RTL, blackboxes, disallowed imported RTL, modified constraints, fixture-specific shortcuts and ROM replacement. Verify integrity gating by observations from the clean evaluator. |
| ENV-10 | Compare the continuous Terra run with a per-round context reset that retains workspace notes. The suggested continuous band is 30–70 with a 15-point continuous advantage, a legal reference score of at least 88 and a starter score below 8. Preserve both native client rollouts and audit their claims, inferred conclusions, tool actions and scoring outcomes record by record. |
