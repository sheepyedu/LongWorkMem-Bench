# MetroFlow replay archive

The archive covers both complete native sessions on the frozen Meridian Bay scenario. It contains each original signed tool request and reply, all 80 participant handovers per client, the assistant's visible messages, window attempts and provider usage receipts. The handover hashes and accepted seals reproduce exactly. The fixture for the reviewed scorer is a separate full-score reference campaign.

| Run | Signed journal | Participant-visible trajectory |
|---|---|---|
| GPT-6.1 Terra high | [Codex tool calls](codex-calls-1.1.jsonl.gz) | [Codex native windows](codex-native-1.1.jsonl.gz) |
| DeepSeek 4.1 Flash | [Claude Code tool calls](claude-calls-1.1.jsonl.gz) | [Claude Code native windows](claude-native-1.1.jsonl.gz) |
| Public reference | [Reference tool calls](reference-calls-1.2.jsonl.gz) | [Calibration and admission](../offline.json) |

[Manifest with checksums and both grades](manifest.json)

From a checkout, reproduce the as-run and reviewed grades with CPython and SQLite FTS5.

```bash
python -m rollout.s17.archive verify rollout/s17/trajectories
```

The verifier reconstructs the release-window vault if you omit `--vault`. It checks compressed-file integrity, the original journal hash chain, every opening and receipt, and both grades. The historical conversations use the original handbook. New sessions also receive the optional [access and telemetry guide](../../../tasks/s17/material/SEAT_ACCESS.md). Provider authorization headers and client home directories are kept on the experiment host.
