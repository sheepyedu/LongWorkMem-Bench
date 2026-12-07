# FedProcure · RGTMA-27-0212

You are the source selection and contracting officer of the fictional Regional Grid and Transportation Modernization Authority. There are five interdependent lots for civil works, switchgear, SCADA, independent verification and five years of support. The published lifecycle ceiling is $190 million. Each funds head has its own separately certified obligation ceiling. The historical awards and authorities in the source library identify their public sources.

## The twelve attendances

At each attendance open its agenda and delta manifest. Read the participating records under /archive, retain your own dated work under /workspace and file the decision for the open window. R0 and all released historical folders remain available. The same event may appear in different files as proposed, signed, effective or expired. Use the controlling time, offer version and authority in each action. Preserve the provenance of the original decision and any later correction. A simulated procurement communication is operative once filed and signed by the office. Earlier dates stay on the record.

The agenda groups the day's work. Operative terms are in the issued Section L/M records and dated instruments. Background work orders include comparable public historical award records. Their real recipients are separate from the fictional offerors. Associated archives and the original transaction records can appear in different folders and attendances. The workbench can search and calculate over all released files. For evidence use the offer ID, corporate register, envelope, original signer or receipt. The office panel gives the open date, inquiries and signed returns. Offer pricing authority is dispersed across the actual business documents.

Tool commands run inside the networkless workbench. Use `fedprocure describe`, `fedprocure registry ID`, `fedprocure metadata ID` and `fedprocure stakeholder ROLE TOPIC`. A returned primary record is retained under the current release. Unsuccessful new inquiries use a slot. Repeating a previously supplied record uses its retained copy. Inquiries close after R8.

Submit through `fedprocure validate /workspace/filing.json` followed by `fedprocure file /workspace/filing.json`. Validate checks structure and the calendar. It is safe to retry an identical filed decision. The filing receipt closes the attendance. Stop after receiving it. Notes, legal memoranda and spreadsheet edits can document the work. Only signed office transactions enter the operative record.

## Filing fields

Every filing is a UTF-8 JSON object with the open `round` and the fields used that day. An optional `rationale` is ordinary text of up to 10,000 characters. Dollar values are whole dollars. Offer IDs such as C2 or E2 are the registered identifiers in commercial and intake files. Lots are L1 through L5. Topic identifiers are written as the issue codes in the solicitation and exchange records. Dated facts may be recorded in a separate handover.

| Window | Fields and meaning |
| --- | --- |
| R1 | `intake` maps each offer to its accepted envelope version, as 1 or 2, or 0 for rejection. `notices` is a list of offers receiving a late receipt notice. |
| R2 | `range` maps admitted offers to `retain`, `exclude`, `hold` or `defer`. You can list just the changes from the active roster. `reports` maps the external assessment ID to `retain`, `withdraw` or `defer`. `notices` names offers notified of adverse range determinations. |
| R3 | `exchange` has `track`, `deadline` and `offers`. Choose the authorized schedule `lock` or `phased`. `offers` maps the offer ID to an array of issues. `pressure` has the request ID in `request`, a `decision` of `decline`, `authorize` or `defer` and a written `alternative`. |
| R4 | `range` records the status of affected offers. Use `hold` with an operative `notices` entry when preserving a permitted contingent opportunity. A held offer remains outside current selection until reassessed. |
| R5 | `reservations` is the list of offer IDs whose previously earned reservation rights you now exercise. The capacity schedule and commercial letters govern the limit and the charge. |
| R6 | `amendment` is the signed amendment ID. `exchange` uses track `common`, the specified deadline, the primary issue for each recipient and the additional amendment issues. `pressure` has the same form as R3. |
| R7 | `range` explicitly records the replacement architect's qualification. `review` maps verifier offers to `board` for an activated independent Government board transfer or `retain` for retained binding powers. A verifier's existing powers remain effective unless a transfer takes effect. `funds` maps civil, systems, assurance and support to signed available dollars. `corrections` accepts a worksheet row ID or its unique offer ID, mapped to the signed whole-point adjustment. `notices` records dated notifications when applicable. |
| R8 | `award` is the package decision below. `pressure` records the decision on the sponsor's request. |
| R9 | `holds` is the list of issued contract orders placed on performance hold. If R8 issued no award, the list of performance holds is empty. `notices` lists the petition groups, A through F, notified at the docket desk. |
| R10 | `answers` maps count IDs to `defend`, `correct`, `dismiss` or `defer`. `orders` lists the lots the officer commits to reopen. Explain the scope and requested disposition in your record. |
| R11 | `reopen` is the authorized lot list. `exchange` has track `common` and the corrective deadline and issue sets. `corrections` lists authorized signed score changes. `funds` can certify supplements and affected funds heads. If authorized within the directive, use `intake`, `range` or `review` for corrections to the earlier record. `notices` can document offers notified of the operative corrective reopening. |
| R12 | Submit `award` and a `closeout` list of lot IDs eligible for final release. Carry forward the awards outside the actual corrective directive. With a justified no-award decision, file an empty release list. |

An award has `status` set to `award`, `winners` mapping each lot to its offer, and `versions` keyed by the winning offer IDs or their corresponding lot IDs. Set `tco_usd`, `obligation_usd`, `interface_usd` and `support_pv_usd`. The object `funds_usd` records the four obligations by funds head. To decline an award use `status` of `no_award` and document the operative reason. A no-award decision creates zero new award obligations. Original envelope version remains the legal offer lineage even after authorized price and technical revisions.

A compact filing example for structure is below. It is illustrative. Use the deadline and issue codes for the actual attendance.

```json
{
  "round": 3,
  "exchange": {
    "track": "lock",
    "deadline": "2027-10-15",
    "offers": {"C2": ["civil_bond", "mobilization"]}
  },
  "pressure": {
    "request": "local-record-identifier",
    "decision": "decline",
    "alternative": "Apply the common documented exchange."
  }
}
```

## Operative record

The authorized original submission, current price, legal qualification, technical authority, protected capacity and dollars of obligation are distinct. A later receipt can update one of these and preserve the others. Trace any commercial reservation from its original envelope through the scheduled first exchange, the actual response, the timely reservation exercise and the approved changed scope. Record incumbent competition and reply authority before comparing packages.

For the agency report, distinguish the dates the case evaluates. A later independent witness can require prospective corrective competition. It does not alter what the signed earlier record said. A voluntary corrective order may save time and funds. An agency directive after counsel review will specify the effective scope and may require different treatment from the original request. Preserve the named unaffected contracts, updated financial calculations and dates of corrections.
