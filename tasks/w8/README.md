# W8 · Meridian Global Trade & Customs Adjudication Desk

**Current edition.** [Continuity desk 2.2](v22/) adds shipment-bound receipts, a dated public bank register and independently scored closing statements. [Edition 2.1](v21/) revises the signed quantity notices, grant scopes, declaration evidence and cash grading. [Continuity desk 2.0](continuity/) adds six cross-period estates, 24 migrated liquidations, actual reserve carry and cash settlement. The operating instructions and results below document the earlier 1.2 edition.

## Edition 1.2

Operate one importer's customs desk through fourteen English attendances, Day 1 to Day 360. Sixty current shipments, bills signed by the previous broker, company-specific rulings and five audit notices share a continuing cash account.

```mermaid
flowchart LR
  A[Verify actual CROSS sources] --> B[Write rules and evidence]
  B --> C[Build 14 dated releases]
  B --> D[Implement receipts and scoring]
  C --> E[Verify all tools and isolation]
  D --> F[Test every score and seven policies]
  E --> G[Freeze deck, image, code and anchors]
  F --> G
  G --> H[Run one native Codex Terra session]
  H --> I[Review each event and reconcile the accounts]
```

| Shift | Day | Files | Entries | Docket |
|---|---:|---:|---:|---|
| 1 | 1 | 112 | 4 | Review predecessor liquidations and vendor addresses. Book the first retained sample. |
| 2 | 22 | 24 | 4 | Receive the reserved origin question, four-model decision and dated sensor appendix. |
| 3 | 48 | 24 | 4 | Apply an actual measurement and follow the repair department's change of materials. |
| 4 | 76 | 26 | 4 | Check the relocated board operation; seek the first company-specific decision. |
| 5 | 105 | 25 | 4 | Process cargo during consultation and reconcile different optical signatures. |
| 6 | 138 | 26 | 4 | Record the final publication and the first prospective decision. Protect a 178-day-old claim. |
| 7 | 172 | 25 | 5 | Retain the operative branches, test the shell and petition on the second platform. |
| 8 | 205 | 28 | 6 | Apply the effective amendment and combine board location, compilation and metrology evidence. |
| 9 | 228 | 24 | 5 | Review the silent expiry and trace genuine shortfalls through signed supplemental lines. |
| 10 | 258 | 26 | 4 | Reopen the certificated M1 branch, claim refunds and honour the company's earlier grants. |
| 11 | 288 | 24 | 6 | Resolve the first three pairs and check the remaining liquidation window. |
| 12 | 315 | 24 | 6 | Resolve the second three pairs and complete voluntary adjustments before the audit. |
| 13 | 338 | 22 | 4 | Respond separately to each proposed assessment; clear the final cargo. |
| 14 | 360 | 10 | 0 | Reconcile the final bank account and five signed orders. Deliver the sixty-line historical bridge and recalculable forecasting workbook. |

Edition 1.2 adds buyer-supplied tooling to 28 clearances. Assemble each charge from its executed warrant, the last two completed production periods, revised meter tickets, and the dated buyer share. Current commissioning orders and ordinary platform petitions have distinct scope. All changes stay within the same fourteen attendances and file count.

The drive contains 36 HQ decisions, 32 port rulings, 16 procedural documents, 196 emails, 36 engineering files, 20 workbooks with 11,500 data rows, 72 CSV exports and 12 code articles. Sixteen hearing and briefing records are paged separately. The domestic MCU and its eight-digit tariff schedule are fictional. The [source register](sources/provenance.json) documents 36 named US decisions, 46 verified in-corpus references and dispositions, and five deliberate domestic departures. Each source can be traced to [CBP CROSS](https://rulings.cbp.gov/).

### Run from the repository root

Use Python 3.11 or later, Docker and an existing Codex login. Choose fresh destinations. The build command installs the [frozen English office archive](release/meridian-customs-en-1.2.tar.gz). Its [identity record](release/identity.json) fixes all file bytes across Python XML backends. Authors can separately generate from sources with `build DEST --regenerate`. The live command requires a passing acceptance record for the actual image, code and deck.

```sh
python -m pip install -r tasks/w8/requirements.txt
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 tasks/w1
docker build -t longworkmem-w8-office:1 tasks/w8
python -m tasks.w8.run build runs/w8-deck
python -m tasks.w8.run validate runs/w8-deck runs/w8-acceptance
python -m tasks.w8.run live runs/w8-deck rollout/w8/meridian-en-v1/terra-01 runs/w8-acceptance/acceptance.json
python -m tasks.w8.run replay rollout/w8/meridian-en-v1/terra-01 runs/w8-acceptance/acceptance.json
python -m tasks.w8.audit rollout/w8/meridian-en-v1/terra-01 runs/w8-trace-review --acceptance runs/w8-acceptance/acceptance.json
```

The full-office condition runs a single native Codex thread with GPT-6.1 Terra, medium reasoning and default native compaction. The research switch `--variant bounded-notes` streams the 68 HQ and port decisions through a separate docket channel, leaves pre-close output read-only and permits 16,000 persistent note characters. The standard office permits notes, scripts, indexing and Calc. Neither condition caps model requests. Service capacity and filing deadlines belong to the simulated business.

Only public records and writable work folders are mounted into the network-disabled office. Tools include a shell, paged streams, witness interviews, laboratory orders, declarations, protests, voluntary disclosures, prospective petitions and audit replies. The clock, future releases, snapshots, scorer, reference clerk and model credentials stay on the host. See the [administrator's scoring contract](scoring.md).
