---
name: w7-release-audit
description: Publish or review a frozen W7 Meridian Plant A release, including its English office, twelve-shift business trajectories, replayed grades and native usage.
---

# W7 release and trajectory audit

From the repository root, read the current edition identifiers in `tasks/protocol.py`, the office commands in `tasks/w7/README.md` and the release index in `rollout/w7/README.md`. Compare a trial only with controls from its material and scoring editions.

## Check the office the participant received

Follow all twelve `trace/release-NN.json` manifests. Resolve withdrawn `input/loan/` items in host custody after shift two. Check file hashes and actual language in the work orders, charter, dated forms, correspondence, registers and workbook cells. Include branches exercised by the reference clerk and the blind trials. Read the visible sheet names and cell text from XLSX XML. A multilingual font-family name in the default Office theme is package metadata.

Run each blind trial in a fresh office and a single native session across its twelve shifts. Verify the participant mount and the actual provider tool catalogue. The three exposed operations are shell, instruct and statement. Keep the ledger, scoring code, control policies and provider journal on the host.

## Reconstruct a disputed score

Run `python -m tasks.w7.run replay RUN` on the sealed run. Preserve its existing grade before invoking `python -m tasks.w7.run grade RUN`, which writes `RUN/grade.json`. Compare every observation and the five group totals. Workbook grading needs the run parent visible to the Docker VM. Check the converter on a known good frozen delivery when the infrastructure fails.

For each disputed claim, identify the shift, the words in the signed instrument, the corresponding receipt, and the state at cutoff. An accepted dispatch instruction can contain refused orders. A posted refund can improve liquidity without increasing contribution. Verify each of those outcomes separately. When the material permits two readings, report a sensitivity calculation against the same frozen transactions and keep the edition's official result identifiable.

## Publish the trajectory and usage

Match office calls to returns in physical JSONL line order. Keep shift and line numbers so the public business transcript can be checked against the event hashes. Project the prompt, completed assistant messages, tool arguments and business returns. For bulk shell output record exit status, byte count and digest. Keep private reasoning, transport envelopes, raw request bodies and credentials on the experiment host.

For Claude Code, sum provider usage receipts per attempt. Prompt totals include repeated context and cached tokens. Record missing breakdowns as unavailable. Count native `system/compact_boundary` events and cross-check the session journal. For Codex, use the native cumulative usage and its compaction events. When publishing, distinguish a supported accounting error from an inference about the participant's intent.
