# W5 · Group consolidation and exchange appeals

## Frozen English rollouts

Each model started from an empty native Claude Code session on material v3, instance 17217/A. Both completed twelve shifts with the same three office tools. The office froze the submitted work at each deadline. Each transcript contains the shift prompts, participant messages, office calls and tool results in event order. Terra’s interrupted segment is labelled separately. Independent replay reproduced every scored observation.

| Model and replay | Score / 100 | Usage receipts / attempts | Observed input incl. cache | Observed output | Native compactions |
|---|---:|---:|---:|---:|---:|
| [GPT-6.1 Terra (low)](gpt-6.1-terra/audit32-17217-A/) | 9.6000 | 102/110 | 8,494,012 | 47,871 | 3 |
| [DeepSeek 4.1 Flash (Ark)](deepseek-v4.1-flash/audit32-17217-A/) | 26.4667 | 194/194 | 13,915,965 | 223,201 | 2 |

Terra's ninth shift resumed at the eighth frozen boundary after six upstream disconnects and an interrupted request. The partial shift had produced one local panel and no mail. It was repeated with the same prompt and model via a streaming connection. The request totals include both segments. The partial segment's six shell calls are listed separately. Provider charges were unavailable. Each model ran once on this instance. [Transport record](../../docs/results/w5/group/audit32/terra-transport.json)

From the repository root, select either bundle above and set `bundle` to its directory. Use an empty directory on a Docker-shared volume for the replay.

```sh
bundle=rollout/w5/deepseek-v4.1-flash/audit32-17217-A
(cd "$bundle" && shasum -a 256 -c SHA256SUMS)
gzip -dc "$bundle/transcript.jsonl.gz" | head -n 1
mkdir /shared/w5-replay
tar -xJf "$bundle/replay.tar.xz" -C /shared/w5-replay
python -m tasks.w5.run replay /shared/w5-replay
```

[English task and scoring contract](../../tasks/w5/) · [Known scoring and instruction limitations](../../docs/results/w5/group/audit32/contract-review.md) · [Earlier W5 trials and original replay bundles](https://github.com/sheepyedu/LongWorkMem-Bench/tree/07ff340004c8ca04ca54c9d30af162c1c94fc8d8/rollout/w5/)
