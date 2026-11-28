# C2 · Customer identity migration and delivery recovery

The English release uses the fixed business instance 17217/A and the final-1 scorer.

| Model and harness | Shifts completed | Score | Checks passed |
|---|---:|---:|---:|
| Qwen 3.8 Flash + Claude Code | 10/10 | 96.00 | 760/780 |

The [English rollout](qwen3.8-flash/public-en-v1/) contains the ten public prompts, model-visible tool calls and results, frozen artifacts, subscriber receipts, checkpoint scores, request usage, and SHA-256 checksums. Provider reasoning and account telemetry are omitted from the published package.

Build the task image, then run the independent replay from the repository root.

```sh
docker build -t longworkmem-calendar:1 -f tasks/c2/Dockerfile tasks/c2
python -m tasks.c2.replay rollout/c2/qwen3.8-flash/public-en-v1 --image longworkmem-calendar:1
```

[Task specification](../../tasks/c2/) · [Release verification](../../docs/results/c2/)
