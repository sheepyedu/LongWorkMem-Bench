# W11 · Nexus–Meridian native Codex trials

Both trials use the fixed English instance 17217/A, one fresh native Codex thread per trial, the model gpt-6.1-terra at medium effort and the default compaction settings. The host released one round at a time. The seat had the task shell and seven business tools in a network-isolated office. The host retained the unmodified business journal, every on-wire request body and every exchange with app-server.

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
