# W2 edition 6 · financial close across two blind runs

Codex with GPT-6.1 Terra (low reasoning effort) scored **41.6800/100**. Claude Code with DeepSeek 4.1 Flash scored **79.4489/100** under the same reviewed 6.1 score contract. Both finished ten shifts. Comparison of the two archives matched all ten user prompts, the per-shift published file hashes, the Docker image, and instance 17217/A. Independent Docker replay reproduced the Terra grade, the DeepSeek original grade of 77.4489, and its reviewed score. The historical DeepSeek run and its original grade remain available.

| Outcome | Terra + Codex | DeepSeek + Claude Code |
|---|---:|---:|
| Tender and satellite score / 32 | 25.6800 | 26.8216 |
| Performance clearing score / 68 | 16.0000 | 52.6273 |
| Cumulative input / cached input tokens | 8,645,342 / 8,507,520 | 91,866,042 / 90,016,512 |
| Output / total tokens | 16,389 / 8,661,731 | 664,022 / 92,530,064 |
| Native compactions / business tool calls | 0 / 127 | 10 / 1,109 |
| Provider requests | Unobserved | 1,044 |

## Filed work and cash actually settled

A fully settled lot has a first wire, a closing adjustment citing its actual first receipt, and zero residual cents separately for the seller, assignee and revenue. The reconciliation starts with the prior seller advance, adds both transmitted movements by their actual named accounts (including negative recoveries), and compares to the independently computed final entitlements. This diagnostic adds no points. Absolute outstanding exposure below sums the absolute residual on each account of each lot; it is a reconciliation measure and is not a realized loss.

| Responsibility | Terra | DeepSeek |
|---|---:|---:|
| Initial delivery valuation, filed / required | 0/36 | 36/36 |
| Initial delivery valuation, equipment tax / ancillary tax correct among filed | No filings | 26/36 and 5/36 |
| First wires, fully correct / filed | No filings | 0/36 |
| Restated awards, fully correct / filed | No filings | 2/36 |
| Final adjustments, fully correct / filed | No filings | 0/36 |
| Final adjustments, correct seller / assignee / revenue legs among filed | No filings | 2/36, 28/36, 29/36 |
| Fully settled lots / required | **0/36** | **0/36** |
| Absolute residual across all beneficiary accounts | **USD 100,216.05** | **USD 2,665.64** |

Terra reconciled all 144 opening gross values in the tender, including port-duty evidence that DeepSeek missed. It also submitted the correct waterfalls for all 36 lots, all 32 baseline transport choices and all 32 final bookings. Those filings earned all 16 of Terra's performance points. At shift 8 Terra acknowledged leaving the valuations, first wires and workbooks outstanding. At shift 9 it reported the restatements outstanding. The closing bank journal contains no adjustments. The final four shifts completed normally; inspection found no failed business tool response in these shifts that prevented filing the cash orders. The workbook diagnostics agree with the handover reporting the workbooks missing.

DeepSeek recorded every financial case. Its equipment tax was wrong on all ten certified assets below the measured-use threshold; its ancillary tax was wrong on all 27 independent-carrier cases. It allocated an assignee share at the initial cut on twelve lots before the performance assignments took effect. All 36 final adjustments cited their original wire, but only two seller corrections were exact. Terra left no financial filing on which to assess whether its California tax and recovery calculations would have avoided those errors.

The observed gap is **37.7689 points**; **36.6273** come from the added performance responsibilities. It demonstrates a difference in task execution in these two sessions. The systems used different harnesses, had different context exposure, and each contributed one run. The sample does not establish stable model ranking, within-model variance or a causal effect of compaction. On the strict complete-close endpoint both systems are at the floor; coverage and account-level residuals distinguish them.

The report now uses the reviewed assertion results for every register, including equivalent facility rank numbering, and supports native Codex usage counters. Missing provider-request telemetry stays unobserved. A regression checks that misdirecting money between the two beneficiaries cannot produce a complete close by matching the combined total. All 24 W2 regression tests passed. These reporting changes leave the 6.1 score contract and weights intact.

[Per-lot amounts and receipt-based status](settlement-by-lot.csv) · [Machine-readable comparison](v6-pair.json) · [Terra archive](../../../../rollout/w2/gpt-6.1-terra-codex/performance-17217-A/) · [DeepSeek archive](../../../../rollout/w2/deepseek-v4.1-flash/performance-17217-A/)
