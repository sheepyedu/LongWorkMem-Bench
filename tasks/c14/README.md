# C14 · SiliconECO

SiliconECO is a six-release engineering benchmark for a dual-hart Hazard3 RISC-V controller. Participants repair and integrate RTL, prepare a Sky130 B0 implementation, and make two scoped revisions against frozen manufacturing and customer records.

The [published evidence](../../rollout/c14/) includes the current case, both continuous native trajectories, and offline replay instructions. [HANDOFF.md](HANDOFF.md) records the historical engineering handoff and the pinned source and tool inputs.

Edition `siliconeco/1.1` uses real carrier stimulus, relocated ISA fixtures, measured register-mask checks, and an evaluator that binds formal credit to observed integration behavior. The immutable 50 MHz constraints apply to the placed digital block. Gate replay applies the recorded metal configuration to the frozen B0 netlist. The two continuous native-client runs used the sealed 1.1 edition.

Edition `siliconeco/1.2` exposes the loaded image digest, offers bounded waveform intervals over complete simulations, and gives participants access to the actual frozen-B0 gate replay and post-placement timing through the public R6 checks. It shares the 318 loaded fixtures and all 26 scoring weights with 1.1. An infrastructure fault leaves the total score pending until a clean verification run.

Edition `siliconeco/1.3` publishes the B1 and B2 contact budgets, seals the private observations of each accepted release and checks all expected fixtures before grading. The exact signoff boundary earns full setup credit when the placed report has nonnegative slack and zero TNS. A completed evaluation uses calibrated area and CoreMark references. The 20 ns period, nominal Liberty corners, loaded workloads and score weights are shared with the earlier editions.

- [Participant contract](public/TASK_CONTRACT.md) defines the workspace, eight `eco-cli` operations and freeze boundaries.
- [Source lock](source-lock.json) pins the upstream RTL, firmware, process models and tool sources.
- [Host continuation notes](HANDOFF.md) record reproducible commands, validated observations and unresolved faults.

Run project commands from the repository root on the server system disk. The host owns the hidden cases, scoring and future releases. A participant seat mounts only its editable workspace and released archive, and reaches a single model endpoint through the host relay.

## Verification order

1. Build the case and its instrumented releases with `tasks.c14.author.prepare` and `tasks.c14.author.diagnostics` in the locked EDA image. Check all input hashes before using the case.
2. Replay the reference, starter and an independent reference repeat in distinct output directories with `tasks.c14.author.calibrate`. Give the starter the reference's `reference-metrics.json` with `--reference`. Run both `tasks.c14.preflight` transport fixtures. Keep the serial and parallel replay observations for the same public fixture set.
3. Run `tasks.c14.author.offline_checks` with those results and pass its report to `tasks.c14.author.calibrate ... seal`. The seal binds the evaluated case, source, Docker image and PDK. Keep it on the host.
4. Use `tasks.c14.native` for continuous or per-release reset sessions. Give `tasks.c14.author.evaluate` the calibration file with `--reference`. Use `tasks.c14.author.audit` to index the native streams, retained client histories, shell events, office events and model traffic. Keep provider credentials in the trusted controller environment.
