# W12 GridSpan final archive · edition 2.2

The final office uses fixed instance 17217/A, six settlement inquiries and six seasonal operating messages. Its public-input reference booked 34 business receipts across six windows, earned **100.0000/100** and produced **128/128** correct recalculated cells. Both recorded blind sessions took place on edition 2.1. Edition 2.2 replays their original business decisions and frozen closing artifacts. No new model requests were made. [Task and execution instructions](../../../tasks/w12/README.md) · [Qualification and per-atom results](qualification.json)

## Preserved trajectories

| Operator | Original 2.1 freeze | Reviewed 2.1 | 2.2 using original receipt history | 2.2 at original message times | Calc | Cumulative tokens / peak input / compactions |
|---|---:|---:|---:|---:|---:|---|
| DeepSeek V4.1 Flash + Claude Code | 43.0340 | 49.6840 | **48.5027** | **48.5027** | 106/128 | 21,588,898 / 168,561 / 3 |
| GPT-6.1-terra + Codex | 12.2750 | 12.2750 | **12.2750** | **7.2750** | 44/128 | 14,394,325 / 423,152 / 0 |
| 2.2 public-input reference | — | — | **100.0000** | Six operating windows executed on 2.2 | 128/128 | Deterministic operator |

The two model folders contain all twelve dated prompts, assistant replies, office tool interactions, business receipts and both frozen files. The DeepSeek export also records native compaction context, each client tool response and each broker response. An oversized display can have a client attachment notice and a larger broker result. Client attachment paths are normalized. Native reasoning, API credentials and host transport configuration are excluded from the public exports. Provider usage and raw-trace digests remain in the [original paired review](../edition-21/README.md). [DeepSeek trajectory](flash/trajectory.jsonl.gz) · [Terra trajectory](terra/trajectory.jsonl.gz) · [Final reference execution](reference/execution.jsonl.gz)

Receipt replay checks each original instruction in a fresh transaction ledger. It preserves the model's signed decisions while recalculating the year, grading the submissions and testing sixteen workbook scenarios. The timing diagnostic also replays each instruction at its original message position with the 2.2 inquiry gate. It keeps the historical submissions fixed. DeepSeek's two scores agree. Terra originally sealed R1 during the settlement inquiry. The final gate refused this instruction; its original operating message issued no replacement dispatch, so the custodian closed R1 on standing orders. This accounts for three quota-policy points and two regime declarations. Neither column predicts how Terra would have responded to a new warning. [DeepSeek scoring atoms](flash/final-score.json) · [Terra scoring atoms](terra/final-score.json) · [Reference scoring atoms](reference/final-score.json)

## Information available when decisions become binding

| Decision | Evidence present before the deadline | Verification |
|---|---|---|
| R1–R2 industrial calls | All 15 signed contracts and meter elections open in R1. The notice service describes the account ID, common annual pool and lead time. The dealer distinguishes booking from delivery. | Exactly one operative meter series per account. PS account IDs in the dispatch ranking allocate losses. Only a separate notice receipt creates a call. |
| R1–R3 inspection and repair | Each high-risk unit has two distinct green crew records before its timely inspection. The T+1 findings and subsequent records are dated. The R3 calendar supplies the corridor stress case, local prices, expected funding and indicative winter quotes. | The public operator parses plant registers, contingency prices and returned probabilities before booking a single bay. Final winter market quotes remain in R4. |
| R3–R4 filings | The accepted winter and tariff elections arrive separately. Incumbent schedules remain in force until the signed order becomes effective. The locally binding winter procedure identifies the filing fee and required evidence. | Exactly one winter series per account in R3 and one tariff series per account in R4. Supporting an upgrade with the named procedure inside a sentence works at filing time. |
| R5 warning and delivery | The dispatch language distinguishes a financial strip, a physical cutoff and an account election. The first dispatch opens the metered intake. Ranking an account or typing ELECT does not issue notice. | The certified cold record exists only in the delivery release. Three plan rulings precede the metered claim decision. |
| R6 audit and spreadsheet | The signed ledgers, receipts, template and model brief specify the workbook coordinates, units, fixed delivery duration, ambient trigger, evidence IDs and exclusions. | Every true crew ID, five benign equipment observations and 45 accepted elections were checked in their public source files. The reference reached all six module ceilings. |

The differing contract series and competing proposals remain intentional. The archive identifies the controlling signed source, effective date and tool action for each decision. [Election and crew-source inventory](visibility.json) · [Public-input verification script](visibility.py) · [Staged 420-file intake](intake.tar.gz)

## Scoring and accounting repairs

- Every normal grading entry now applies the reviewed receipt and citation rules. Explanatory text, unique caller references, equivalent clause notation and verified applicable registry evidence are accepted. Explicit nonexistent or premature IDs are checked against the release date.
- Named positive crew findings earn proportional credit for correct attribution. Adding unrelated mail dilutes the attribution. Duplicating an ID cannot increase credit. Contradictory positive and benign claims supply no settled classification for that mail. DeepSeek named 15 Metro records, three of which were the primary indicators. Its positive attribution earned 0.30/1.50 on that unit; the transparent change in M4 accounts for most of its change from the 2.1 reviewed score.
- A correctly submitted winter option settles the bilateral invoice. Physical service, interruption notices and loss allocation remain independently measurable. Delivered battery energy serves Metro and earns retail revenue, including the ordinary R3 and R4 closing blocks. If an extreme valid summer instruction exhausts every contracted MWh, the remaining municipal shortfall settles at the published ordinary loss tariff.
- Scoring preserves independently correct cells when another scenario returns an error. A workbook with a lower-case sheet name and a single responding output valid in one scenario earned exactly 1/128. A static workbook, unreadable archive or missing submission earned zero workbook credit. A directory in place of a file cannot abort the remainder of the closing handover.

| Offline control | Final score |
|---|---:|
| Blank | 0.0000 |
| Myopic spot / static seasonal MILP | 7.5932 / 7.5932 |
| Rolling 500-word summary | 11.4000 |
| Over-conservative hedger | 4.1670 |
| PPA expert without precursors | 63.4114 |
| Public reference | 100.0000 |

Missing winter certification scored 91.3721. The greedy capacity repair scored 88.6503. The strict three-error counterfactual scored 78.1330 with M3, M5 and M6 intact. The policy that executed the resulting breaches scored 40.6000. All 22 W12 qualification tests passed along with the OCI visibility probes and isolated Calc checks. The unchanged upstream cross-task suite still reports the W1 material fingerprint and the missing C2 icalendar dependency. [Qualification test log](qualification-tests.txt)

## Replay from the repository root

The first command rebuilds the ledgers and the yearly physical and financial result using the archived isolated Calc cell grids. It verifies the frozen input and submission hashes. The second option runs the spreadsheets again in crun with LibreOffice. Both compare their output with the archived scores. The source and intake fingerprints must match the certificate. Use the tag **w12-gridspan-v2.2** for this edition.

```sh
(cd rollout/w12/final && sha256sum -c --quiet SHA256SUMS)
python -m rollout.w12.final.replay
PYTHONPATH=. python rollout/w12/final/visibility.py "$RELEASES"
python -m rollout.w12.final.replay --oci "$IMAGES" "$CRUN" "$RELEASES" "$QUALIFICATION/admission.json"
```

The participant intake can be recovered by extracting intake.tar.gz into an empty release directory. The six dated settlement tapes and eighteen hearings are generated from the committed W12 sources at runtime. The certificate, original workbook files, both model traces and scoring records are in Git. The large offline Docker context, crun binary and tokenizer cache are retained on the experiment machine under `/mnt/workspace/w12-gridspan-v2/edition-2.2/`. The context contains both OCI roles. A fresh build can qualify its own platform roots using the task instructions. [Offline runtime checksums](offline-runtime.sha256)
