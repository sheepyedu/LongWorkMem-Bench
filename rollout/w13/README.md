# W13 WallGuard native trials

Both native clients received the same fourteen-window schedule. The trial
archives preserve the frozen questionnaire, submissions, provider replies and
the later scoring audit.

| Client and model | Submitted windows | Native compactions | Frozen score | Final review |
|---|---:|---:|---:|---:|
| Claude Code + DeepSeek 4.1 Flash | 14/14 | 0 | 55.84 | 58.06 |
| Codex + GPT-6.1-Terra | 13/14 | 1 | 27.23 diagnostic | 27.45 diagnostic |

Codex compacted automatically in window 9. Provider-reported request input
dropped from 229,396 to 25,531 tokens across that boundary. The original
terminal call and a same-session recovery were blocked upstream. Its diagnostic
uses only accepted decisions with an empty terminal close. The final audit
replayed the original submissions under the reviewed evaluator.

[Task](../../tasks/w13/) ·
[Raw trajectories, checksums and audit](https://github.com/sheepyedu/LongWorkMem-Bench-artifacts/tree/w13-wallguard-final/w13)
