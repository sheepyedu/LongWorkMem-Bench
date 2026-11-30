# W2 blind runs

| Edition | Harness and model | As run | Reviewed |
|---|---|---:|---:|
| [Original tender · 17217/A](deepseek-v4.1-flash/17217-A/) | Claude Code · DeepSeek 4.1 Flash | 96.4667 | 95.9667 on the same evidence |
| [Framework credits · 17217/A](deepseek-v4.1-flash/framework-17217-A/) | Claude Code · DeepSeek 4.1 Flash | 83.3003 | 91.5675 on the same evidence |
| [Revisions · 17217/A](deepseek-v4.1-flash/revisions-17217-A/) | Claude Code · DeepSeek 4.1 Flash | 78.2778 | 78.2778 on replay |
| [Long records · 17217/A](deepseek-v4.1-flash/revisions-complex-17217-A/) | Claude Code · DeepSeek 4.1 Flash | 89.0000 | 89.0000 on replay |
| [Satellite commissions · 17217/A](deepseek-v4.1-flash/satellite-17217-A/) | Claude Code · DeepSeek 4.1 Flash | 84.0379 | 84.0379 on Docker replay |
| [Satellite commissions 5.1 · 17217/A](gpt-6.1-terra-codex/satellite-17217-A/) | Codex · GPT-6.1 Terra (low) | 100.0000 | 100.0000 on Docker replay |
| [Performance clearing · 17217/A](deepseek-v4.1-flash/performance-17217-A/) | Claude Code · DeepSeek 4.1 Flash | 77.4489 | 79.4489 after accepting consistent ordinal rank |
| [Performance clearing · 17217/A](gpt-6.1-terra-codex/performance-17217-A/) | Codex · GPT-6.1 Terra (low) | 41.6800 | 41.6800 on 6.1 Docker replay |

The framework run also has a retrospective score of **85.1667** under 2.2. [Per-check comparison and controls](../../docs/results/w2/score-2.2.md)

Claude Code bundles report per-request token counts. Codex reports per-shift differences in native thread usage. Each bundle contains a business transcript, per-shift frozen journal prefixes and output snapshots, submitted attachments, per-atom grades and SHA-256 checksums. The raw provider captures remain on the experiment host. See the [audit and controls](../../docs/results/w2/) and the [task and replay instructions](../../tasks/w2/README.md).
