# S8 · Tidal Atlas trajectories

The official pilot has four independent Claude Code sessions using DeepSeek V4.1 Flash: two full 66-watch histories and two fresh verified-record controls (briefing plus one operating watch). SHA-256 covers all published replay bundles and audit ledgers.

- [Formal sessions](paired-v3/) include original game orders, all player tools and receipts, native text and tool events, upstream requests and completions, grade, and per-watch evidence.
- [Development sessions](development/) preserve both first control mistakes, both stopped campaigns and both startup failures. Their completed prefixes are audited separately. Partial runs have no campaign grade.
- [Pilot results and reviewer observations](../../docs/results/s8-tidal-20261130/) identify what was physically delivered, what was only reported and what changed during calibration.

```sh
(cd rollout/s8 && shasum -a 256 -c SHA256SUMS)
docker build -t longworkmem-tidal:3 tasks/s8
run=$(mktemp -d)
tar -xf rollout/s8/paired-v3/long-inlet.tar.xz -C "$run"
python -m tasks.s8.grade "$run"
python -m tasks.s8.audit "$run"
```

Only game evidence is exported. Complete original gateway and client logs and their raw file hashes remain on the experiment machine.
