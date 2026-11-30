# C7 · RankLab paired trial

| Model and harness | R1 /12 | R2 /20 | R3 /22 | R4 /22 | R5 /24 | Total /100 |
|---|---:|---:|---:|---:|---:|---:|
| [DeepSeek 4.1 Flash · Claude Code](deepseek41f-claudecode-01/) | 9.57 | 16.25 | 17.89 | 11.32 | 15.57 | **70.60** |
| [GPT-6.1 Terra · Codex, low](gpt61terra-codex-01/) | 7.89 | 14.00 | 10.73 | 11.70 | 9.83 | **54.16** |

Each directory contains five English user-visible transcripts, five independent Linux ARM64 release bundles, all 35 final scoring receipts and a run manifest with usage and checksums. The transcripts include model messages, tool calls, visible results and rejections. Provider traffic, private reasoning, credentials, host paths and preliminary scores are excluded from the public export.

Both agents passed all 20 behavior checks and returned correct outputs in all 15 timed groups. Most of the efficiency gap came from tiled execution and historical replay. DeepSeek underwent three native compactions and one authorized interruption of a self-selected 32 MiB probe. Its session continued. A grader socket startup failure required three outstanding R4 behavior checks to be scored on the original release. Terra recorded zero compactions. A single paired trial cannot estimate repeated-run variance or isolate memory effects from engineering skill.

To replay, build the runtime from the [task instructions](../../tasks/c7/README.md). Set RELEASES to an absolute path to one published run and WORK to an empty Docker-shared directory. From tasks/c6 run:

```sh
mkdir -p "$WORK/calibration"
tar xzf artifacts/reference-linux-arm64.tar.gz -C "$WORK/calibration"
for s in 1 2 3 4 5; do
  mkdir -p "$WORK/entries/r$s"
  tar xzf "$RELEASES/r$s.tar.gz" -C "$WORK/entries/r$s" || exit 1
done
python3 grade.py "$WORK/entries" "$WORK/grades" --calibration "$WORK/calibration" --replay 31
```

The original grades used the earlier English public wording and participant image identified in each manifest. Replaying the submitted binaries measures the same work again. The final task also clarifies the English contract and improves worker startup and preview validation.
