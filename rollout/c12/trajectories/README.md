# C12 participant trajectories

Each transcript contains the participant task, visible assistant messages,
tool calls and tool results in native session order. Each call is linked to
its upstream request number in the manifest. The Flash transcript also records
its two automatic compactions. System and developer instructions, provider
reasoning, compaction summaries, credentials and private harness logs stay off
the public transcript. The host keeps the original audit records.

| Native session | Requests | Tool calls with matched results | Sealed submissions |
|---|---:|---:|---:|
| [GPT-6.1 Terra high with Codex](terra-codex/manifest.json) | 56 | 55 | 5 |
| [DeepSeek 4.1 Flash with Claude Code](flash-claude/manifest.json) | 182 | 190 | 5 |
| [Earlier Terra high with Codex](terra-earlier/manifest.json) | 48 | 44 | 5 |

Each directory contains a gzip-compressed JSONL transcript, five source
archives, their SHA-256 manifest, and trusted measurement observations.
The suffix on each original submission ID is the SHA-256 of its canonical
file inventory. The separate archive hash verifies the downloaded package.

From the repository root, replay the measured Flash result with:

    python -m tasks.c12.host.replay_score rollout/c12/trajectories/flash-claude/observations.json.gz

The same command accepts the observation package for either Terra session.
The paired trials were run with workstation edition 2. The current published
workstation is edition 2.2. [Frozen evaluator packages](../final/evaluators/manifest.json)
