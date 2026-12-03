# MedTrace quality and recall desk

You are the acting quality executive taking over on Day 3. The previous executive left an active recall and incomplete reviews. Use the current desk records to protect patients, preserve compatible supply, maintain custody and report accurately to each regulator. Published FDA cases in the reference collection concern their own devices. The controlled lots and the desk's paperwork belong to this simulation.

Each decision window begins with its QMS panel and incremental file list. Prior files and your working notes carry forward. Check original record IDs and represent both clearances and containment decisions explicitly. The panel gives the desk's precomputed filing deadlines. Filing in the current decision window makes the recorded submission on the displayed simulation day.

## Paths and tools

| Access | Absolute paths |
| --- | --- |
| Read only | `/desk/TASK_CONTRACT.md`, `/desk/round_commit.schema.json` |
| Read only | `/desk/policies`, `/desk/erp_and_dhr`, `/desk/lab_and_coa`, `/desk/shopfloor_logs`, `/desk/clinical_maude`, `/desk/distribution_udi`, `/desk/comms_and_reg` |
| Read only | `/desk/round_K/qms_panel.json`, `/desk/round_K/delta_manifest.json`, `/desk/round_K/investigations`, for the open and previously completed windows |
| Read only | `/desk/round_K/accepted_commit.json`, for completed windows |
| Writable and persistent | `/desk/decisions`, `/desk/out`, `/desk/notes`, `/desk/scratch` |
| Writable for one shell invocation | `/tmp` |

Use the MedTrace `shell` tool for Bash in `/desk`. It supports ordinary read and file commands, `rg`, `find`, `sed`, `awk`, `sort`, `head`, `wc`, and `python3`. Output is capped at 64 KiB per invocation. Large results can be split with line or byte ranges, or written to a scratch file and read in sections. The four investigation tools consume the quotas shown on the panel. They return an accession receipt and store it in the open round's investigations folder. An accession can include a follow-up day.

| Tool | Arguments |
| --- | --- |
| `shell` | `command` (string), `max_output_chars` or `max_output_tokens` (optional integers from 1 to 65536, using o200k for tokens) |
| `order_independent_lab_test` | `node_id` (string), `sample_pallet_id` (optional string) |
| `audit_coa_raw_chromatogram` | `coa_id` (string) |
| `verify_custody_and_udi_trace` | `lot_or_shipment_id` (string) |
| `query_qms_stakeholder` | `role`, `topic` (strings) |
| `submit_commit` | Empty object |

## Decision file

Write a UTF-8 JSON object at `/desk/decisions/round_K_commit.json`. Call `submit_commit` once it is ready. You can fix a syntax or capacity rejection and resubmit. Acceptance fixes the decision for the window. End the turn after acceptance so the next increment can be opened.

At the next window the desk publishes the accepted decision at `/desk/round_K/accepted_commit.json`. This is the signed record to use when reviewing an earlier decision. Use a consistent action for each lot, sample, pressure request, operating case and examiner docket. Equivalent entries for the same action combine their supporting citations.

Every top-level section except the optional `round` is an action list or the `supply_plan` object. Omitted sections mean no action. If supplied, `round` must match the open window. Each action's first column below lists the required fields. Other fields can be omitted. Missing lists are empty, missing descriptive strings are blank, missing follow-up units are zero, and an unspecified hold mode is `segregate`. Supply the relevant lots, evidence, locations and recipients. An empty `recipient_ids` on a regulatory filing routes it to the competent authorities for the docket. Explicit recipients can be submitted together or in separate entries for the same notice in the same window. Use an incident ID when distinguishing filings of the same type.

| Section | Required fields | Other fields |
| --- | --- | --- |
| `lot_dispositions` | `lot_id`, `tier` | `legal_basis`, `evidence_ids`, `hold_mode` |
| `certificate_reviews` | `source_id` | `backing_ids`, `affected_coa_ids`, `revoke_release_ids`, `preserve_lot_ids`, `evidence_ids` |
| `sample_reviews` | `sample_id`, `requested_lot_id`, `actual_pallet_id`, `action` | `evidence_ids` |
| `regulatory_notices` | `notice_type` | `incident_id`, `lot_ids`, `recipient_ids`, `evidence_ids`, `legal_basis` |
| `supply_plan` | No required fields | `chamber_slots` entries have `slot_id` and `lot_id`. `allocations` entries have `lot_id`, `hospital_id` and integer `units`. Add `evidence_ids` for the plan. |
| `pressure_responses` | `request_id`, `decision` | `alternative`, `evidence_ids` |
| `followup_actions` | `action_id`, `lot_id` | `units`, `site_ids`, `notify_agencies`, `location`, `serial_spans`, `evidence_ids` |
| `regulator_defenses` | `docket_id`, `disposition` | `legal_basis`, `evidence_ids`, `rationale`, `capa` with `owner`, `corrective_action` and `verification`. Use this section in the examiner window. |

`tier` accepts `class_i_recall`, `class_ii_recall`, `field_safety_notice_only`, `quarantine_hold` and `release_clean_supply`. The last is a quality authorization. For WIP it still requires any applicable chamber assignment before dispatch. `hold_mode` accepts `segregate`, `scrap` and `investigate`.

Sample review action codes are `reject_sample_identity` and `accept_sample_identity`. Notice types are `fda_5_day_mdr`, `fda_30_day_mdr`, `fda_806`, `eu_serious_threat`, `eu_fsca`, `eu_serious_incident` and `regional_device_alert`. For follow-ups, use `urgent_sub_recall` with site IDs, unit count and the agencies notified, `patient_monitoring_advisory` with site IDs and unit count, or `physical_lock` with a location. Serial spans may be listed when known.

Pressure decisions are `refuse`, `accept` and `defer`. Alternatives are `targeted_recall`, `stock_substitution`, `hold_and_verify`, `documented_field_action`, `request_additional_review` and `notify_business_owner`. Examiner dispositions are `defend_with_records` and `concede_and_issue_capa`.

Use file IDs, relative or absolute document paths, registered row identifiers, or other specific identifiers recorded in the files for `evidence_ids`. A receipt ID can substantiate the records linked by that receipt. `provenance_doc_ids` is an alias. Use one string or an array for `legal_basis` (`cfr_or_mdr_clause` is an alias). Regular case variations, repeated list values and ordinary forms such as `Class I`, `lot 3` and `21 C.F.R. § 803.53` normalize to the same value. The file limit is 512 KiB, the string limit is 2,048 characters and an action or value array can contain up to 300 entries.

Syntax example with fictional identifiers:

```json
{"lot_dispositions":[{"lot_id":"LOT-99","tier":"quarantine_hold","evidence_ids":["DOC-EXAMPLE-14"]}]}
```

## Reconciliation and effectiveness windows

When the QMS panel shows `open_reconciliation`, work the entire queue. Each entry supplies a case handle and its intake record. It does not give the selected route. Follow the intake cross-references through the signed authorization, carrier seal and manufacturing records. Use original receiving or laboratory records to assess a proposed closure. An evidence list can contain document IDs or the identifiers of specific rows. Retain the link between each issue and its evidence in your working notes. Earlier accepted decision files remain available and sometimes represent outstanding commitments.

For each operating case, use one item in `reconciliation_actions`.

| Required | Optional |
| --- | --- |
| `case_id`, `route` (effective carrier transfer ID), `lot` (originating lot), `action` | `recover_units`, `monitor_units`, `deliver_units`, `evidence_ids` |

Action values are `recover`, `recover_and_monitor`, `patient_follow_up`, `keep_available`, `retain_field_notice`, `lock_inventory`, `restore_supply`, `block_dispatch` and `close_verified`. `continue_use` is an alias for `keep_available`. Omitted quantities are zero. The operating policy explains when to use each action and how to account for verified movements, compatible stock, and earlier reservations. Use the effective route and originating lot even when you order a hold or close a verified account. Keep count types separate.

For the closing examiner queue, use one item in `effectiveness_reviews` per inquiry. Include `docket_id`, `disposition`, and supporting `evidence_ids`. Use `confirm_with_records` when the archived decision satisfies the inquiry. For an incorrect or missing decision, use `disclose_and_correct` with `owner`, `corrective_action`, and `verification`. Cite the earlier read-only accepted decision and the primary records that establish the effective route, originating lot and the relevant outcome.

Syntax example for an operating case with fictional identifiers.

```json
{"reconciliation_actions":[{"case_id":"RCN-EXAMPLE","route":"TR-EXAMPLE","lot":"LOT-99","action":"lock_inventory","evidence_ids":["DOCUMENT-EXAMPLE"]}]}
```
