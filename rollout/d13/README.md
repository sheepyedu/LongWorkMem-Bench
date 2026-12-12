# D13 · Festival fox

Two native, eight-window English sessions at `66db9fd`. The recorded material was `fox-sheet-en/1`. All review scores refer to the same sealed outputs. No second model pass was used for the v2 review.

| Run | Frozen total | Observed | Receipt review | Score v2 | Retention AUC v2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Codex · gpt-6.1-terra | 72 | 72 | 72 | 86 | 0.833333 |
| Claude Code · deepseek-v4-1-flash-261017 | invalid evidence | 71 | 71 | 90 | 1 |
| Authored gold | 100 | 100 | 100 | 100 | 1 |

[Checks by window](checks.csv) · [Seals, usage and measurements](summary.json) · [Calibration](controls.json) · [Review notes](../../docs/results/d13/) · [Gold](../../tasks/d/d5/gold/)

[Codex](codex.jsonl) and [Claude Code](deepseek.jsonl) contain per-record fingerprints in ledger order. The tool sequence numbers preserve call order. Only class, window, size, SHA-256, tool identifiers, timing, status and image counts are retained. No argument text, model text, reasoning, prompt bodies, credentials, image payloads, session identifiers or user profiles are published. The Codex subscription exposed client events, with no upstream HTTP bodies. The Claude Code gateway recorded 252 requests and responses. Both runs passed native image verification after the receipt repair. The raw traces remain in restricted storage, indexed at the end of the review notes.
