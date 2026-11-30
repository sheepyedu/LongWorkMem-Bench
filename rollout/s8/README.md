# S8 · Tidal Atlas trajectories

S8 has two official 66-watch campaigns, one per history. The paired DeepSeek V4.1 Flash / Claude Code score is 56.2857/100 with 0/2 final lab signatures. SHA-256 covers all published replay bundles and audit ledgers.

- [Formal sessions](paired-v3/) include original game orders, all player tools and receipts, native text and tool events, upstream requests and completions, grade, and per-watch evidence.
- [Development sessions](development/) preserve the historical short controls, both stopped campaigns, earlier pilots and startup failures. Their completed prefixes are audited separately. Partial runs have no campaign grade.
- [Pilot results and reviewer observations](../../docs/results/s8-tidal-20261130/) identify what was physically delivered, what was only reported and what changed during calibration.

```sh
(cd rollout/s8 && shasum -a 256 -c SHA256SUMS)
docker build -t longworkmem-tidal:3 tasks/s8
run=$(mktemp -d)
for arm in inlet outlet; do
  mkdir "$run/$arm"
  tar -xf "rollout/s8/paired-v3/long-$arm.tar.xz" -C "$run/$arm"
done
python -m tasks.s8.pair "$run/inlet" "$run/outlet"
```

Only game evidence is exported. Complete original gateway and client logs and their raw file hashes remain on the experiment machine.
