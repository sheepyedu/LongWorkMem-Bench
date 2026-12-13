# C11 · MetaSolver

The four-shell, 240-vehicle C11 edition has its own [OrbitCraft 2.2 task package](orbitcraft/) and [Terra and DeepSeek evidence](../../rollout/c11/orbitcraft/). The MetaSolver workshop below retains its original protocol.

Maintain a CPU solver for civil Earth-observation dispatch across five successive service periods. Production shifts combine attitude changes, eclipse-dependent energy, FIFO storage, inter-satellite links, shared ground stations, transmitter cooldown and synchronized stereo looks. The service register, late contract notices and original commitments remain relevant when cloud events require a repair.

The development workstation is an offline Docker container with C++17 and Rust entry points, chronological contact indexes and a public physical checker. It opens with 152 supplied files, including 32 small development missions and 92 service records. The final workspace contains 316 supplied files plus the agent's own work and saved diagnostics. The five English orders are under public/orders. The private profiling and acceptance populations are disjoint. The participant receives only the staged workspace and shell.

Build the workstation from the repository root with `docker build -t lwm-metasolver:dev tasks/c11`. The host's Linux perf observer is separate and is the only measurement component requiring PERFMON. The solver runs as an unprivileged user, offline, with one core and 512 MiB. The independent checker verifies output before quality is computed. Local tests require a C++17 compiler, Python, NumPy and SciPy.

```sh
python -m unittest discover -s tasks/c11/tests -v
```

Host maintenance is organized by function: release.py renders the public work orders and documents, suites.py creates independent case populations, calibrate.py and linux_controls.py verify actual solver witnesses against a dual-certified LP relaxation, and judging.py checks frozen deliveries. The host's private scorecard has 19 top-level items worth 100 points. Formal model runs require the joint acceptance receipts for C10 and C11. Research evidence distinguishes plain greedy, portfolio reference, forced-strategy ablation and independent model submissions.

The offline Rust desk uses fixedbitset 0.4.2 and smallvec 1.13.2 for cancelled contacts and per-spacecraft contact lists. `make check-rust` exercises both native implementations and reconciles their contact ownership on all 32 public missions and ten boundary fixtures. Upstream sources and licenses are archived under sdk/rust/vendor. [fixedbitset](https://github.com/petgraph/fixedbitset), [smallvec](https://github.com/smallvec/smallvec).
