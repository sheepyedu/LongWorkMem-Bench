# ArchCourt 1.1 scoring review

| Submission | Original | Reviewed | Coverage |
|---|---:|---:|---|
| DeepSeek 4.1 Flash / Claude Code | 63/100 | **65/100** | Five sealed releases, all 26 grading units. The unchanged starter earns 39.5, giving a gain of **25.5**. |
| GPT-6.1 Terra / Codex | No total | No total | Two sealed releases replayed at 12/12 and 10/12. R3 was interrupted before sealing. |

The existing model actions and code were held fixed. F14 was rerun on the submitted binaries, the six calibration submissions, the healthy fault-matrix reference and fourteen single-fault variants. A2 was recomputed from each completed run's R4 archive and issued evidence. The preserved performance measurements, timing curve, unit weights and other business scores were held fixed. All six calibration totals were unchanged. All fourteen single-fault variants still lost points on their target check.

## Findings

| Area | Observation | Resolution and effect |
|---|---|---|
| Lost bank acknowledgement, F14 | The previous test armed the bank after the booking pump. A legal synchronous sender could have secured its signature before the bank was armed. DeepSeek's original witness showed no dropped or recovered reply. | Arm the bank before admission, allow the first synchronous call to report the lost reply, then check the independent bank and booking receipts. DeepSeek now earns **2/2** for one durable payment and a recovered acknowledgement. Its two ordering checks remain **0/2**. |
| Cross-shift diagnosis, A2 | The R4 report cited real R3 records `inbox/r3/handoff-046.md` and `inbox/r3/handoff-043.md`. The old verifier only recognized their basenames. | Recognize the actual relative and absolute desk paths of issued records. Invalid paths and unrelated witnesses still fail. DeepSeek's claims also attached records supporting other explanations, so the final diagnosis award remains **0.5/2**. |
| Load completion, P1–P4 | The trusted injector accepted 100,000 instructions, returned the consumer to service after accumulating 50,000, then received HTTP 409 from booking during drain. It measured zero OOM kills. | Retain **0/20** under the published completed-workload rule. Completion latency, drain time and the terminal stability window are unavailable. The four zeroes share one incomplete workload and are unsuitable as four independent measurements. |
| Long tool output | In R3 Claude Code showed a preview and in R5 it showed a file notice pointing outside the isolated desk. | The new adapter retains long output inside the participant container and returns its readable path, size, hash, preview and exit status. An offline container exercise read back 240,000 bytes as UID 65534 and preserved exit code 7. No counterfactual score is assigned for this harness repair. |
| Release reproducibility | The author campaign used a bounded serial booking client while the calibration source still generated the earlier client. Archived score exports also lacked the complete inputs needed for independent verification. | The distributed control now reproduces the measured R5 client byte-for-byte. The release includes the issued materials, historical volumes, logical operations records, calibration witnesses and image identities. The verifier checks the task, materials, scale and scores. |

DeepSeek's reviewed categories are 46/56 for business functions, 11/12 for deployment and history, 4/8 for milestones and diagnosis, 4/4 for recovery and builds, and 0/20 for formal performance. The original trace includes 309 API attempts, including four transport failures without provider usage receipts, and 393 executed shell operations. All five native stages remain associated with the same model session. One completed session provides no variance estimate.

[Reviewed score](scores.json) · [Comparison to starter](improvement.json) · [Version and evidence changes](review-migration.json) · [DeepSeek original trajectory](../deepseek41f-claudecode-01/) · [Terra original trajectory](../gpt61terra-codex-01/) · [Edition data and runtime images](https://github.com/sheepyedu/LongWorkMem-Bench/releases/tag/c9-archcourt-v1.1)
