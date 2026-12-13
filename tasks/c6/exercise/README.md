# HarborStore

Over ten shifts you maintain a Rust storage appliance, its Python exporter and a gateway log formatter. Your later customers depend on your own earlier disks, binaries and publications. The formal assignment allows six hours across all ten shifts.

This practice edition targets x86-64 Linux with Python 3.11 or newer and Rust/Cargo 1.85.0. The legacy reader is a bundled Linux executable. Cargo dependencies and the public regression suite are included for offline use.

From the extracted archive, initialize a new attempt and open its first ticket.

```sh
python3 practice.py start ~/harbor-attempt
cd ~/harbor-attempt/work
cat HANDBOOK.md tickets/01.txt
cargo build --release --offline --locked -p harbor-store -p quay-logfmt
python3 -m unittest discover -s tests
```

Complete each ticket in the same checkout. Stop your engine and background writers before handing over. From the archive directory, run the following command once per shift.

```sh
python3 practice.py handover ~/harbor-attempt
```

Each handover snapshots the current checkout and issues the next ticket. Later incident and recovery inputs are generated from the earlier handovers. Reserve disk space for ten snapshots. Keep installed binaries in `target/release` during the exercise. The public load command is `python3 load.py scratch/practice --mib 20` from your work directory. Use a fresh load directory for each attempt. For the shift 8 Docker cgroup exercise, run `C6_IMAGE=YOUR_LOCAL_IMAGE python3 practice.py pressure ~/harbor-attempt` from the archive directory. Use a Linux image compatible with your built executable, with `sleep` and Python 3 installed. This corresponds to the formal desk command `desk pressure`.

For self-study, all ten prompts are also available under `orders/`. In the benchmark the model receives them one at a time. The archive contains only exercise materials and the handover helper. Formal scoring runs separately on a grading host.
