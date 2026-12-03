# C13 participant trajectories

Each transcript includes the participant prompts, visible assistant messages, tool calls and tool results in native session order. Tool events include their provider request number and native session line. Session instructions, provider reasoning, credentials and private host diagnostics are kept with the original DSW logs. The indexed snapshot archives contain the exact source bytes stored by intake, including rejected manifest attempts.

| Native session | Provider requests | Calls and results | Sealed snapshots | Clean score |
|---|---:|---:|---:|---:|
| [terra-high-01](terra-high-01/manifest.json) | 51 | 47 | 6 | 0.00 |
| [terra-high-02](terra-high-02/manifest.json) | 54 | 53 | 8 | 0.00 |
| [terra-high-03](terra-high-03/manifest.json) | 60 | 59 | 6 | 0.00 |

Each manifest identifies the transcript, original and replayed observations and individual source archive digests. The receipt's digest covers the canonical inventory of source files. The archive digest covers the compressed download. [Scoring and source audits](../../../docs/results/c13/README.md) · [Evaluator packages](../evaluators/README.md)

Re-export from the original host logs using `python -m tasks.c13.host.export_public RUN TRACE_AUDIT DEEP_REVIEW DESTINATION`. The experiment's three raw rollouts and the per-file evidence inventory remain on the designated host. [Host evidence inventory](../../../docs/results/c13/host-evidence.json)
