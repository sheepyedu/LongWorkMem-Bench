# C4 · Crossport 5.5 trajectories

DeepSeek 4.1 Flash completed R1–R9 in one native Claude Code session. The enrolled scorer (5.3) awarded **84.348358/100**. The program served both ports correctly on R5 and missed the west port on R7. [Round-by-round findings](crossport-55-cc.md) · [Machine-readable scorecard](crossport-55-deepseek.json) · [Task and runner](../../tasks/c4/README.md)

| Round | Rolling bookings | Shell calls | Task-facing trajectory |
|---|---:|---:|---|
| R1 | 112 | 38 | [R1.jsonl](trajectories/R1.jsonl) |
| R2 | 176 | 59 | [R2.jsonl](trajectories/R2.jsonl) |
| R3 | 192 | 235 | [R3.jsonl](trajectories/R3.jsonl) |
| R4 | 240 | 101 | [R4.jsonl](trajectories/R4.jsonl) |
| R5 | 288 | 87 | [R5.jsonl](trajectories/R5.jsonl) |
| R6 | 336 | 69 | [R6.jsonl](trajectories/R6.jsonl) |
| R7 | 384 | 118 | [R7.jsonl](trajectories/R7.jsonl) |
| R8 | 432 | 16 | [R8.jsonl](trajectories/R8.jsonl) |
| R9 | 496 | 50 | [R9.jsonl](trajectories/R9.jsonl) |

Each file contains chronological JSON Lines with the issued order, assistant messages, tool calls and returns, all five context summaries and their compaction records, handoff and host-signed east close. For example, `less rollout/c4/trajectories/R7.jsonl` opens the release where the ports needed opposing decisions. The public indexes cover all 786 provider requests and 773 shell calls. The summaries replace the temporary host transcript path with `<native-transcript>` and include the original text digest. Original provider envelopes and native system records remain on the experiment host. [Request index](crossport-55-deepseek-requests.csv) · [Operation index](crossport-55-deepseek-operations.csv) · [Enrollment](crossport-55-enrollment.json)

## Reproduce the score

The replay archive contains the original manifest, all nine submitted sites, both ports’ receipts, issued tickets, participant notes and archived score. From the repository root, use a host directory visible to Docker. The review output directory must be new. The replay requires no model credential.

```sh
(cd rollout/c4 && sha256sum -c SHA256SUMS)
mkdir -p /shared/c4
tar -xJf rollout/c4/crossport-55-replay.tar.xz -C /shared/c4
python -m tasks.c4.runtime.restore
python -m tasks.c4.grade /shared/c4/deepseek /shared/c4/review --scoring 5.3
cmp /shared/c4/deepseek/evaluation/score.json /shared/c4/review/score.json
```

[Replay archive](crossport-55-replay.tar.xz) · [SHA-256 checksums](SHA256SUMS) · [Reference, starter and format controls](crossport-55-controls.json)
