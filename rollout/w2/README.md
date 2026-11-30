# W2 · Frozen English rollouts

Both sessions used English material edition 6, instance 17217/A and the same ten user prompts and Docker image. Each bundle includes a redacted business transcript, the frozen artifacts and journal, individual checks and native usage evidence.

| System and bundle | As run | Under scoring contract 6.1 | Fully settled |
|---|---:|---:|---:|
| [Claude Code + DeepSeek 4.1 Flash](deepseek-v4.1-flash/performance-17217-A/) | 77.4489 | 79.4489 | 0/36 |
| [Codex + GPT-6.1 Terra, low](gpt-6.1-terra-codex/performance-17217-A/) | 41.6800 | 41.6800 | 0/36 |

With the [task images](../../tasks/w2/) installed, run these commands from the repository root using an existing Docker-shared directory. The first command checks the original DeepSeek grade and prints the reviewed grade JSON. The second checks the complete Terra grade and prints its score.

```sh
python -m tasks.w2.evidence review-ranks rollout/w2/deepseek-v4.1-flash/performance-17217-A /shared
python -m tasks.w2.evidence replay rollout/w2/gpt-6.1-terra-codex/performance-17217-A /shared
```

[Comparison and account-level results](../../docs/results/w2/performance/terra-comparison.md) · [Rollouts from earlier W2 editions](https://github.com/sheepyedu/LongWorkMem-Bench/tree/42bc79b9b68607c6034df5a26f334aa64c2379c3/rollout/w2)
