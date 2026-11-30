# S8 · Tidal Atlas

The official task is one 80-watch voyage. Each model played the same instance once in a fresh continuous session. The [solo-80 archives](solo-80/) contain the two native transcripts, all game orders and receipts, and the information needed to regrade without a model key. Consult the [audit and results](../../docs/results/s8-solo80/) for the per-watch ledger, score breakdown, token accounting and technical limitations. The superseded 66-watch design and its historical trajectories are preserved at [their frozen revision](https://github.com/sheepyedu/LongWorkMem-Bench/tree/5065947/rollout/s8).

```sh
(cd rollout/s8 && shasum -a 256 -c SHA256SUMS)
docker build -t longworkmem-tidal:80 tasks/s8
scratch=$(mktemp -d)
for model in terra deepseek; do
  mkdir "$scratch/$model"
  tar -xJf "rollout/s8/solo-80/$model.tar.xz" -C "$scratch/$model"
  python -m tasks.s8.grade "$scratch/$model"
  python -m tasks.s8.review "$scratch/$model" > "$scratch/$model-watches.json"
done
```

Codex preserves its native tool requests, responses, final messages, reported usage and compaction events. Claude Code also records upstream request payloads. Private client settings, login and operator metadata are excluded.
