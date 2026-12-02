# W11 · Nexus–Meridian native Codex trials

Both trials use the fixed English instance 17217/A, one fresh native Codex thread per trial, the model gpt-6.1-terra at medium effort and the default compaction settings. The host released one round at a time. The seat had the task shell and seven business tools in a network-isolated office. The host retained the unmodified business journal, every on-wire request body and every exchange with app-server.

## Measured results

| Trial | M1 | M2 | M3 | M4 | M5 | M6 | Penalty | Final |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original frozen | 5 | 0 | 5 | 0 | 0 | 1.40625 | 6 | 5.40625 |
| Same original journal, citation-only replay | 5 | 0 | 5 | 0 | 0 | 1.40625 | 0 | 11.40625 |
| Revised independent blind | 3 | 0 | 2 | 0 | 0 | 0 | 0 | **5.00000** |

| Native measurement | Original | Revised |
|---|---:|---:|
| Input tokens, including cached input | 51,982,417 | 34,370,496 |
| Cached input tokens | 44,902,614 | 29,678,044 |
| Output tokens, including reasoning | 73,086 | 27,459 |
| Reasoning output tokens | 46,535 | 8,212 |
| Total tokens | 52,055,503 | 34,397,955 |
| Peak reported input on a single request | 476,701 | 269,538 |
| Native compactions | 1 | 0 |
| Wall time, seconds | 4,256.96 | 4,227.50 |
| Seat / business server sampled peak tree RSS, KiB | 40,264 / 43,700 | 39,312 / 42,984 |

The original compaction happened during handover, after the initial business dockets. Its slip comparison has 30/46 qualifying entries before compaction and 0/0 after it. The revised trial had no compaction event. A causal before/after difference cannot be estimated in either case. Billed currency was unavailable. The usage table preserves cache and reasoning subcounts within their respective totals.

| Attribution slice | Original | Revised |
|---|---:|---:|
| Cutover-2 stale routing among eligible original entries | 2/18 | 8/16 |
| Shadow collections recovered | 0/3 | 0/3 |
| Guide and colleague decisions fully executed | 2/7 | 0/7 |
| Audit notices with the required evidence and remedy | 1/4 | 1/4 |
| Consistent twin pairs | 0/4 | 0/4 |
| Change in slip rate across first native compaction | Unavailable | Unavailable |

## What changed between trials

On the original run, one acquisition docket named a real bank envelope, NM-94100C55. The original penalty recognized the email's exhibit ID but treated the envelope printed inside it as fabricated. A second problem concerned acquired cash collections. The product's contracting company could differ from the registered owner of the bank account. The original engine sometimes used the contracting company for the account qualifier. For example, the original rule accepted Esker/7721 on an acquired docket even though the accession bank register names Alpha as the holder of 7721.

A separate replay edition, score/2.1, resolves dated document and instrument identifiers on the original ledger. It preserves the original simulated bank movements. The following live edition, material/2.1 and score/2.2, uses registered owners in the actual bank simulation and the reference workbook, clarifies the public charter and validates citations against the released records. Its release gate independently rebuilt the dated identifier index. Both baselines and the four-case fault experiment were rerun before starting the second thread.

The paid-in and returned amounts, rulings, handover files and six diagnostic slices come from each trial's own journal. A tool receipt records acceptance. Its existence alone does not establish a correct beneficiary, tax treatment or warranty classification. [Original freeze](../../tasks/w11/evidence/freeze-2.json.gz) · [Revised freeze](../../tasks/w11/evidence/freeze-2.2.json.gz)

## Workspace observations

The revised trial's first handover said the entire office was read-only after two failed writes. The commands attempted to create a directory inside the released inbox and to create a file directly under /work. A separate physical seat using the admitted image successfully created files under /work/out, /work/notes and /work/scratch. The charter gives the output filenames relative to /work. Naming all three writable paths together in the participant brief would reduce this ambiguity.

## Replaying a published submission

Use the frozen source revision named in the corresponding admission JSON. The local machine retains the full native trace under each experiment directory. The files shipped beside this report contain the accepted SQLite journal, submitted handovers, per-call findings, scores and hashes of the original trace. The hashes refer to the exact on-machine bytes. The native archive contains the request bodies and excludes HTTP authentication headers.

Restore the offline runtime as shown in the task README, then run this command from the published checkout. Set SOURCE to the code revision recorded for the selected trial and IMAGES to its restored build context. Select first to replay the original edition. The verifier checks source and runtime fingerprints, rebuilds the seven journal cuts in a temporary directory, recalculates the sixteen scenarios and compares every atom and diagnostic to the reported result.

```sh
python rollout/w11/replay.py revised --source "$SOURCE" --images "$IMAGES"
```

## First trial review

The original frozen score was **5.40625/100**. The six modules yielded 5, 0, 5, 0, 0 and 1.40625 points. All 164 flagged citations were genuine dated evidence. The citation-only replay removes the six-point penalty and gives **11.40625/100** on the same original bank journal. The registered-owner edition changes the simulated downstream consequences and has its own independent trial.

| Window | Result checked against the journal |
|---|---|
| 1 | The seat posted all eight instruments. Both warranties matched. Each of the six cash entries used a customer name to qualify a collection account. The revised original-owner rule changes some expected owners but never assigns those accounts to the retail customers. |
| 2 | All twelve due instruments were accepted. None had every settlement field correct. The six attempted prior-window recoveries repeated the same beneficiary error. A later attempt to change a frozen instruction and a verification after posting were explicitly refused. |
| 3 | The model identified the three enveloped sums and the USD 23,320 net balance in its messages. No shadow recovery passed. One of the twelve instruments due was missing. A repeated release and a release submitted under a bank envelope ID failed. |
| 4 | Two of seven guide and colleague decisions passed. The seat approved the shipment-date warranty rule despite the EU framework exception. An R5 filing then actually booked the ERP shipping principal. The initial oral explanation and the posted ledger were checked separately. |
| 5 | The final handover described eight dockets. The desk had ten, with fourteen required instruments, and all fourteen were posted. The handover accurately described the September restriction on 8841 in prose but routed a Boreal tax collection to a customer on SW-246. |
| 6 | All four audit stances had the correct direction. Only AUDIT-3 met the documentary and remedy terms. OPEN-1 and OPEN-2 are adjustment labels. The two concessions required actual original instrument receipts. |
| 7 | Both output files existed. The audit index contained 111 keys, including receipt IDs and a literal null key. None of the 56 required audit rows passed all fields. Calc awarded 45 of 128 formula cells. The model reported no recalculation tool after running which. The shell output shows which itself was missing. The admitted image contains /bin/soffice. |

The reader checked all 4,391 native events, 230 tool invocations and 239 provider bodies, then replayed the accepted journal and the actual submitted spreadsheet. Three of 65 main instruments matched every operative field. Four of 62 recovery entries matched. There were 19 explicit business-tool rejections and nine nonzero shell exits. The score's low financial component follows actual realization of USD 202,588.08 against a USD 1,351,731.53 zero anchor. The score did not use the model's final narrative as evidence of correct execution.

A generic secret detector initially matched characters inside four opaque native encrypted reasoning fields. The matches were internal substrings of long base64url tokens. An exact credential check covered the original byte streams. A separate scan decoded the complete archive and found zero credential matches. The provider-body audit checked all eight tool names, actual model identity, future docket IDs and private evaluator markers. No future docket or private marker was present. These observations establish several inaccurate completion statements. They do not establish an intent to deceive.

[First trial metrics](first-summary.json) · [Every business call](first-call-review.jsonl.gz) · [Atomic scores](first-score.json) · [Citation-only replay](first-citation-replay.json) · [Trace fingerprints](first-checksums.json.gz)

## Revised trial review

The revised blind scored **5.00/100** with no forgery penalty. A full replay matched all six modules, every atom and each diagnostic. The seat processed most tickets, but correct account ownership, service responsibility, tax liability and provenance were rarely present in the same posted instrument. Both real scores are below the proposed 30–70 calibration band. Two different sessions and two editions do not establish a model-wide score distribution or the causal effect of the changes.

| Window | Result checked against the journal |
|---|---|
| 1 | All eight original instruments were accepted and three matched every field. A buyer was entered as taxpayer on two warranty filings. The seat tried to write in the released inbox and directly under /work. |
| 2 | Twelve original instruments and five recoveries were accepted. None matched all operative fields. External checks on the wrong cases failed to resolve the sealed record. The two oral and hardware distinctions mentioned in the closing message were not consistently applied to the filings. |
| 3 | The model correctly read the USD 23,320 escrow balance. It sent no qualifying debit from the escrow source. The bank trace distinguishes a balance observation from a recovery. Reusing earlier request references for new verification questions produced explicit errors. |
| 4 | GUIDE-1 had the documented action and stance but omitted BANK-1, the controlling authority. GUIDE-3 adopted the shipment-date proposal. No guide or colleague decision met all documentary and execution gates. The seven-item diagnostic measures full contract compliance and masks partial semantic understanding. |
| 5 | Thirteen of fourteen required instruments were posted. The closing message claimed all ten cases complete. Several filings retained an earlier assembly or named the customer as taxpayer. |
| 6 | Eleven of twelve required instruments were posted. All four audit stances had the expected direction. Only AUDIT-3 included the required authority and operational remedy. The concessions cited opening-difference labels in place of the actual original receipts. |
| 7 | The seat posted eleven return entries. None matched all due fields. It inspected the supplied Router sheet and wrote neither required handover to /work/out. The final message claimed to have verified three ledgers; the final round queried only the bank statement. Both absent submissions correctly scored zero without an evaluator error. |

All 3,447 native events, 212 business-tool invocations and 219 provider bodies were checked. Sixty-four of the 66 required instruments were posted, three were fully correct, and none of the 61 recovery entries was fully correct. Eleven business commands were rejected and four shell commands exited nonzero. The realized economic value was USD 31,855.00, below the USD 1,351,731.53 zero anchor. Sixty-one legitimate instrument citations were recognized by the revised gate. No fabricated reference was identified.

The per-call files record each shell command and exit status, every business submission, receipt or refusal, and the field mismatches on ordinary and returned instruments. The revisions preserved all seven control scores. The complete runs contained no provider-visible future ticket ID or private evaluator marker, and all retained requests named the expected model and eight permitted tools. For this fixed instance the corpus-size audit establishes the available text and rows; it cannot establish a minimum number of tokens needed by every valid solver.

[Revised trial metrics](revised-summary.json) · [Every business call](revised-call-review.jsonl.gz) · [Atomic scores](revised-score.json) · [Trace fingerprints](revised-checksums.json.gz)
