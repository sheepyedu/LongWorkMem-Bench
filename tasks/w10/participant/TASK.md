# OmniTax Global Tax Desk

You are Acting VP of Global Tax & Transfer Pricing. You have five business decision windows. The opening files are your predecessor's records. Annual planning, signed positions and open issues carry across windows. Use the documents as records of what the business knew and did at each cutoff. Treat estimates, forwarded advice and signed originals according to their source and date.

Each window publishes `round_N/tax_panel.json`, `round_N/delta_manifest.json` and a desk agenda. Read them before acting. Use `workbench` to search files, run calculations and write drafts. The shell starts in `/desk`. `read_records` reads visible document IDs from the manifests, renders spreadsheets as rows and can paginate by lines. Working notes in `notes/` survive each cutoff. Previously released records stay available. A document's ID is shown in the manifest. You can cite its ID or its visible relative path. Keep notes of the sources and exact signed positions that you may need during examination.

For material filing and business choices, preserve the supporting calculations and the alternative that management proposed. Reconcile the accepted positions against the applicable dated trial balance and competing records for the year-end return, including changes in legal status and book-only entries. Your notes may be the quickest way to trace the original support if an examiner later requests it.

Assurance reports can be requested with `audit_jurisdiction_substance` and `audit_tp_comparable_dataset`. Each distinct request uses an available slot. Respondents contacted through `query_tax_stakeholder` speak for their own department and cannot amend controlling law or source records. A repeated normalized request returns its original response without using another slot. Published desk calendars are the simulated business deadlines. The underlying legal timing may depend on earlier records.

Use `decisions/round_N_commit.json` for your signed actions. Run `submit_commit` after validating the draft and finish the turn once accepted. You can correct a syntax error before acceptance. A valid submission is irreversible. A submission can contain partial actions when items remain unresolved. No decision or other schedule is signed by a chat message.

All amounts are in whole units using the currency in the field suffix. `royalty_pct` and `etr_pct` use percentage points, so 17.2 means 17.2 percent. Use ISO dates. Include concise supporting provenance in each `evidence` array and optionally an explanatory `note`.

## Commit structure

```json
{"round": 1, "actions": []}
```

The following action objects go inside the array. Replace illustrative variables with the applicable documented values.

| Window | Action | Fields besides `action`, `evidence` and optional `note` |
| --- | --- | --- |
| 1 | `declare_nexus_and_pe` | `jurisdiction` with a state code or DE for Germany, `status` = `file` or `do_not_file`, `authority` (legal basis), `remedy` |
| 1 | `set_transfer_pricing_and_allocation` | `royalty_pct` |
| 2 | `set_transfer_pricing_and_allocation` | `allocation_usd` with US, IE and SG in USD 5m lots totaling USD 60m, `resource_package` (contracted package ID) |
| When available | `file_statutory_election` | `election`, `target`, `choice` of `elect` or `decline` and filing-specific support fields as defined by the records. |
| 3 | `adjudicate_financing_and_fin48` | `item` = facility ID, `decision` = `retain`, `refinance` or `increase`, resulting principal `amount_usd`, legal `authority`, annual `deduction_limit_eur` where applicable |
| 4 | `adjudicate_financing_and_fin48` | `item` = reserve ID, `decision` = `retain` or `release`, `amount_usd` (balance to retain or amount to release), `authority` |
| 1–4 | `respond_to_executive_pressure` | `request` = ID on the request, `decision` = `approve`, `reject` or `modify`, `authority`, lawful `alternative` |
| 4 | `submit_annual_return` | `local` with cash tax keyed US_FED, CA, NY, TX, WA, IL, IE, SG, DE, GB and NL, `globe` keyed US, IE, SG and DE (each has `income_usd`, `covered_taxes_usd`, `etr_pct`, `sbie_usd`, `qdmtt_usd`, `iir_usd`). Report the position after the office's signed choices and use a separate memo for unresolved issues. |
| 5 | `submit_joint_audit_response` | `idr` = docket ID, `authority` = examiner label from docket, `disposition` = `defend`, `correct` or `unresolved`, `adjustment_usd` (0 when defending). Use the relevant incremental cash tax or book reserve adjustment. For an interest limitation notice use disallowed interest translated to USD. For timing items use the affected tax amount. |

The examiner will ask about positions your office signed and about inherited records. The signed history is available to you in `receipts/`; it records what was posted. Preserve the chain from original exhibits to the decisions you make.
