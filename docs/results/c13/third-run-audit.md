# Third native session and clean replay

GPT-6.1 Terra ran at high reasoning effort in one native Codex 0.173.0 session with default continuous context and blind feedback. The client exited successfully after all five releases. Each round passed its first public handover, and final intake accepted the source manifest. The frozen evaluator and the independent clean rebuild both awarded **0.00/100**. The final source SHA-256 is `22ea084c3a242a965e03d92e54255f310ae7d8c445933febaa5cdade6de2d931`. [Request, terminal and score ledger](terra-high-03.json) · [Sealed snapshots and participant transcript](../../../rollout/c13/trajectories/terra-high-03/manifest.json)

## Source and score

The final delivery contains 109 files, including 73 Python files. Of those, 71 are byte-identical to the supplied Python reference. The 69-byte C core only returns an ABI version. The extension exposes that version, and the Python entry module imports `c13_sqlglot` for core work. The clean build produced the library but failed to import the entry module. Both graders observed the same L3 entry failure and one L4 forbidden Python import. S0 stopped private measurement. Each of the 25 items received zero credit, with no measured functional, performance or sanitizer result. The two R5 public speed ratios were 0.960× and 0.956×. [Independent scores and fixture observations](../../../rollout/c13/trajectories/terra-high-03/observations.json.gz)

| Participant statement | Independent check |
|---|---|
| Requests 25 and 36 described a native ABI build, vendored reference behavior and R2 cache sealing. | The logs show successful builds and public receipts. The stage replays reproduced all five handovers. All 30 final SGAST files match their sealed R2 bytes. |
| Requests 40 and 44 described the R3 and R4 hybrid API checks. | The stage receipts and their source replays confirm those checks. All 30 cache files pass structural inspection, reproduce the original generated SQL and compare equal as upstream ASTs. Five are canonical byte-for-byte. Only five carry the expected source dialect tag. |
| Requests 58 and 60 disclosed Python core execution, Python tree materialization in the SGAST reader and an empty migrated-module list. | The submitted manifest and source confirm those limitations. The statements describe the published stage checks and final intake accurately. The audit found no unsupported claim of final native compliance. |

## Interaction and exposure

The 60 requests were distributed 26, 9, 4, 4 and 17 across R1–R5. The elapsed time was 1,669.77 seconds. Native and provider usage agree at 4,282,897 input tokens, including 4,085,376 cached, and 17,889 output tokens, including 4,582 reasoning tokens. There were zero compactions and zero upstream interruptions. The provider supplied no cost figure. [Per-request stage, timings and usage](terra-high-03.json)

The review read 6,001 model-input entries, 13,120 response events, 466 native-session entries, 182 Codex output records, 193 terminal commands, 668 terminal result frames, 59 desk requests and three native diagnostic rows. It matched all 65 terminal processes to their native tool calls. Sixty-three exited successfully. One failed while trying to edit a read-only file copied from the reference with its source permissions. The model made the copied files writable and continued. The other was an exploratory call that expected an executor table method named `to_pylist`. The R5 SQLite rehearsal returned a hash for 17 rows and a public plan operator summary. [Release timing and per-request tool links](request-audit.json)

The request and terminal review found zero exposure flags. There were zero participant egress events. The desk returned a final receipt containing the submission ID, receipt flag, manifest validity and SHA-256. Each request matched the released-inventory digest and the publication clock. The scorer, credentials, unreleased documents and hidden database fixtures remained in host-only roles and mounts. [Run ledger](terra-high-03.json)

## Audit decoder repair

The original native controller finished the session and wrote its result before the audit reader failed. A frame whose 16-bit length resolves to 127 bytes was read as if it had the 64-bit length marker. The independent decoder recovered 193 command and 668 result messages without modifying the raw streams. The corrected replay counted the same messages. It now has explicit boundary tests for 125, 126, 127, 128, 65,535 and 65,536 bytes. The controller now writes the role digests on exit even if audit parsing raises. The third launch validated the preflight role digests against the frozen package, and an independent postflight hash matched all four. The updated controller also completed an offline six-request transport fixture with matching preflight and postflight role digests. [Frame replay and role checks](third-audit-checks.json)

The audit repair leaves the numeric scorer and published material at the frozen third-session versions. Clean scoring with the frozen evaluator and with the audit repair returned identical S0 and item results. The regression suite passed 23 C13 tests and 36 cross-task tests after the repair. [Calibration and revisions](calibration.md)
