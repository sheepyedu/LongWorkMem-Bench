# W16 · FedProcure case, native trajectories and replay

Material `fedprocure/long-2.2` covers twelve filing windows and five interdependent lots. It contains 9,647 exhibits and 8,617,848 `o200k_base` tokens, including 8,299 reported U.S. federal award observations. RGTMA, its bidders and the operative records are exercise entities. The market subset and the federal authorities retain pinned public provenance. [Task and production build](../../tasks/w16/long/)

## Real continuous runs

Both tools ran the original `fedprocure/long-2.1` case with one native session and twelve signed filings per seat. Evaluator `fedprocure-score/2.7` reviews that same material and each seat's contemporaneous decisions. The latest material was tested with offline native fixtures. [Original run and 2.6 review](long-2.1-summary.json) · [2.7 usage and scores](review-2.7.json)

| Client and model | Original 2.1 | Review 2.6 | Review 2.7 | Reported total tokens | Recorded R8 → R12 |
|---|---:|---:|---:|---:|---|
| Codex · GPT-6.1 Terra (high) | 66.46 | 70.02 | **75.78** | 34,742,713 | No award → no award |
| Claude Code · DeepSeek 4.1 Flash | 72.81 | 73.41 | **81.67** | 27,793,525 | Issued → funding hold |

The 2.7 review distinguishes justified no-award decisions, issued orders and inadmissible award packages. It credits valid written exchange recipients and actual responsive returns in proportion to the effective record, and grades independently correct ledger components individually. It verifies ranking against signed technical merits and confines corrective changes to the actual authorized scope. A stopped procurement earns decision and closeout credit when supported. Funded award credit requires actual performance of the award conditions. [Scorer and state transitions](../../tasks/w16/long/)

Terra earned credit for the supported decisions to stop and the signed empty release. DeepSeek earned credit for effective exchange replies and correctly reconciled amounts. The review preserved the 24 filing receipts, their panels and all 60 historical dynamic exhibits. It audited 1,044,773 retained lines and kept both terminals and recovery costs intact. The reported total of 62,536,238 tokens includes cache hits. Four Terra requests had no reported usage. [Per-seat record](review-2.7.json)

## Acceptance of material 2.2

An independent full rebuild reproduced the material hash. The verified conditions cover both native clients in continuous and reset modes, including interruption and recovery, with zero provider calls. The regression suite passed 78 tests. Mirrors of both published negotiation schedules received full credit in all three reference variants and produced different chosen packages. [2.2 acceptance seal](acceptance-2.2.json) · [Fixture and regression evidence](verification/) · [Original 2.1 seal](acceptance-as-run-2.1.json)

## Restore and replay offline

Clone this repository and run from its root on a system disk. Python 3.11.11 was used for verification. Allow about 1.2 GiB for the restored artifacts. [Archive index and SHA-256 digests](archive-index.json)

```bash
python3 -m pip install openpyxl tiktoken zstandard
(cd rollout/w16 && sha256sum -c SHA256SUMS)
python3 -m rollout.w16.replay runs/w16-replay
```

The command unpacks the complete 2.2 case, reconstructs the 2.1 case using the archived differences, and restores both runs in a new directory. It verifies both evaluator fingerprints, original and reviewed scores, filing-time panels, released exhibits, all signed receipts and the line inventories. The archived native files include shell, office and provider streams, participant decisions and work products. The replay recompresses provider streams from their exact decoded bytes. Credentials and host configuration stay outside the release.
