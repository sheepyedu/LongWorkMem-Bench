# C9 provider context rejection

The Qwen Flash service in the English variance batch has a 262,144-token window. ArchCourt's Claude Code seat had no explicit compaction window or output allowance. The failed requests were displayed as bridge 502s, while the backend rejected them with HTTP 400.

Re-tokenizing the archived requests on the same service took no generation calls. Two successful nearby requests matched their recorded provider token counts.

| Repeat and request | Input | Requested output | Total |
| --- | ---: | ---: | ---: |
| 03 / 316, accepted | 227,470 | 32,000 | 259,470 |
| 03 / 329, rejected | 231,052 | 32,000 | 263,052 |
| 04 / 334, accepted | 228,438 | 32,000 | 260,438 |
| 04 / 349, rejected | 230,388 | 32,000 | 262,388 |

The Qwen deployment uses a 180,000-token native compaction window and a maximum 16,384 output tokens per request. The adapter accepts these settings explicitly and records them in the run manifest. Published task materials, actions and the business scorer are preserved. Existing adapter callers can continue using their previous Claude Code defaults.

Use the provider tokenizer and the requested output allowance when diagnosing a similar bridge error. Preserve the original trace and settlement before retrying an infrastructure failure.
