# Silent Meridian trajectory archive

The official native runs used 1.1. The two 1.2 action replays run only the previously accepted formation, flight, lattice, and time orders on the revised referee. The public reference is a separate 1.2 run. The visible reports are the final participant-visible messages in each original window.

| Actor | Original 1.1 native journal | 1.1 visible reports | 1.2 signed journal |
|---|---|---|---|
| Codex and GPT-6.1 Terra high | [Journal](terra-native-v1.1.jsonl.gz) | [Reports](terra-reports-v1.1.jsonl.gz) | [Recorded-action replay](terra-actions-v1.2.jsonl.gz) |
| Claude Code and DeepSeek 4.1 Flash | [Journal](flash-native-v1.1.jsonl.gz) | [Reports](flash-reports-v1.1.jsonl.gz) | [Recorded-action replay](flash-actions-v1.2.jsonl.gz) |
| Public reference | — | — | [Isolated reference voyage](reference-v1.2.jsonl.gz) |

[File digests, admission result and full grades](checksums-and-regrades.json). The release excludes provider credentials, internal model reasoning and native session stores.

## Reproduce

From the repository root, use an empty scratch directory of your choice.

```sh
mkdir -p "$SCRATCH/legacy"
tar -xzf rollout/s16/trajectories/referee-v1.1.tar.gz -C "$SCRATCH/legacy"
for family in terra flash; do
  gzip -dc "rollout/s16/trajectories/$family-native-v1.1.jsonl.gz" > "$SCRATCH/$family-native.jsonl"
  (cd "$SCRATCH/legacy" && python -m tasks.s16.scoring "$SCRATCH/$family-native.jsonl")
  python -m rollout.s16.replay_actions "$SCRATCH/$family-native.jsonl" "$SCRATCH/$family-replayed.jsonl"
  gzip -dc "rollout/s16/trajectories/$family-actions-v1.2.jsonl.gz" > "$SCRATCH/$family-v1.2.jsonl"
  cmp "$SCRATCH/$family-replayed.jsonl" "$SCRATCH/$family-v1.2.jsonl"
  python -m tasks.s16.scoring "$SCRATCH/$family-v1.2.jsonl"
done
gzip -dc rollout/s16/trajectories/reference-v1.2.jsonl.gz > "$SCRATCH/reference.jsonl"
python -m tasks.s16.scoring "$SCRATCH/reference.jsonl"
```
