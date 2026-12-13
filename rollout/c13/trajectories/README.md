# C13 participant trajectories

Each transcript includes the participant prompts, visible assistant messages, tool calls and tool results in native session order. Tool events include the native session line. Codex also links tool events to provider requests. The original DSW logs hold session instructions, provider reasoning, credentials and private host diagnostics. The snapshot archives contain the exact source bytes stored by intake, including rejected manifest attempts.

The paired Codex and Claude Code runs and the Terra xhigh run used material 1.2. Each manifest links the as-run score and the replay of the same source using the 2.6 evaluator. [Final task and evaluator](../release-1.3/README.md) · [Final scoring audit](../../../docs/results/c13/final-release-audit.md)

| Formal native session | Provider requests | Calls and results | Sealed snapshots |
|---|---:|---:|---:|
| [Paired Codex Terra high](paired-codex-terra-high/manifest.json) | 64 | 62 | 8 |
| [Paired Claude Code](paired-claude-code/manifest.json) | 327 | 338 | 12 |
| [Codex Terra xhigh](codex-terra-xhigh-01/manifest.json) | 48 | 46 | 6 |

| Native session | Provider requests | Calls and results | Sealed snapshots | Clean score |
|---|---:|---:|---:|---:|
| [terra-high-01](terra-high-01/manifest.json) | 51 | 47 | 6 | 0.00 |
| [terra-high-02](terra-high-02/manifest.json) | 54 | 53 | 8 | 0.00 |
| [terra-high-03](terra-high-03/manifest.json) | 60 | 59 | 6 | 0.00 |

Each manifest identifies the transcript, original and replayed observations and individual source archive digests. The receipt's digest covers the canonical inventory of source files. The archive digest covers the compressed download. [Scoring and source audits](../../../docs/results/c13/README.md) · [Evaluator packages](../evaluators/README.md)

Re-export from the original host logs using `python -m tasks.c13.host.export_public RUN TRACE_AUDIT DEEP_REVIEW DESTINATION`. Set `DEEP_REVIEW` to `-` for a Claude Code run whose audit already includes the line review. Provide repeated `--grade VERSION=PATH` options for a custom set of grade directories. [Host evidence inventory](../../../docs/results/c13/host-evidence.json)
