# C17 · FaultForge 1.4

[Task and runtime setup](../../tasks/c17/) · [Archive index](archive-index.json) · [Regrade results](results.json) · [Validation](validation.json)

FaultForge is a six-release Go storage benchmark covering Raft, cross-region
transactions, mixed-version replicas, WAL recovery and performance under
virtual device faults. This release publishes the final participant case and
the two original continuous trials. Codex used GPT-6.1 Terra high. Claude Code
used DeepSeek V4.1 Flash. Each client resumed one native conversation through
R6 and submitted a terminal source snapshot.

## Independent regrades

| Native session | Prior score | 1.4 score | Sealed releases |
| --- | ---: | ---: | ---: |
| Codex with GPT-6.1 Terra high | 77.07 | 79.31 | 5 of 6 |
| Claude Code with DeepSeek V4.1 Flash | 82.99 | 85.27 | 6 of 6 |

## Restore the archives

Run from the repository root with Python and the `zstandard` package. Each
restore checks the part digests, archive digest and relevant release or
source receipts.

```sh
(cd rollout/c17 && sha256sum -c SHA256SUMS)
for name in case-1.4 codex-continuous claude-continuous; do
  python3 -m tasks.c17.host.release restore --index rollout/c17/archive-index.json \
    --name "$name" --out ".c17-build/published/$name"
done
```

The case contains the public CLI, starter, work orders, replay inputs, profiles
and 16 WAL exhibits. Each trajectory contains the six original release prompts,
assistant messages, tool inputs and outputs, workstation action receipts, the
work orders shown during the run and the sealed source. The public view preserves
source line numbers and hashes. It omits raw provider payloads, private model
reasoning, credentials and the withheld case bank.

Each as-run archive includes the original version 1.2 work orders and the dated
workstation correction that came into effect during the run. Both sessions
continued through the correction. The published 1.4 regrade uses the same
withheld seeds and frozen submissions. See the machine-readable results for
both score revisions, source digests and token counts.

## Scoring review

- Register safety now follows acknowledged history. When a write received no
  majority acknowledgement, the verifier evaluates the recovery read against
  the actual history. The earlier election result remains observable separately.
- A bank replay must return the original keyed receipt after later account
  activity. The repaired storage replica must contain the committed ledger
  value. The policy probe checks the responding leader's durable WAL at the
  point of acknowledgement and independently observes the preserved Telemetry
  lease and batching behavior.
- Performance uses three interleaved paired samples for each YCSB mix. Each
  measure requires equivalent verified work. Timeouts preserve completed
  neighboring cases. Race builds receive an instrumentation-specific deadline.
- Retry and slow-follower diagnosis are scored from behavior. WAL capacity,
  restart durability and steady-state RSS have independent witnesses. A
  malformed transaction reply affects the case that produced it.
- Malformed source paths and manifests are reported before using a seal or
  profile reservation. Unsealed rounds remain unsealed and the next round opens
  on handover.

## Trajectory findings

- Codex used one session and sealed five stages. Replaying its third R3
  submission reproduced a timed-out region handoff, while the reference
  completed the same schedule. Codex's claim that the next release was
  blocked was contradicted by the subsequent R4 handover. Its missing R3 V1
  executable remains absent from the archive.
- Claude Code used one session and sealed all six stages. The original R4
  fixture asked an immutable V1 peer to repair a fault that the V1 contract
  had never covered. Once the probe applied that fault to a V2 peer, the
  original Claude Code session sealed R4.
- Claude Code reported no change in virtual tail latency across workload
  mixes. Its Workload B receipts show 20 ms normally and 24 ms with the slow
  follower. Both submissions recovered all 200,000 verified writes after the
  cluster power cut and exceeded the allowed retained WAL footprint.
- The operator audit indexed 65,474 records from the two runs and found no
  successful access to withheld material or bypass of the simulation layer.
  The observed usage exceeded the 20M scale in one trial, and the measured
  Terra result is above the proposed 30–70 band. No memory-ablation result
  was established by these two trials.
