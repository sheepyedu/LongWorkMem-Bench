# FedProcure · RGTMA-26-0419

You are the source selection and contracting officer for the Regional Grid and Transportation Modernization Authority. There are five jointly evaluated lots, sixteen corporate entities and seventeen initial submissions. The procurement is fictional. The legal reference library and the historical federal award observations identify their public sources. Treat each dated filing and authenticating record in the exercise as part of this RFP's record.

## Files and work cycle

The read-only case archive is mounted at ``/archive``. ``/archive/R0`` contains the solicitation, prior evaluation sheets, initial proposal volumes, contemporaneous records, and the authority library. It is available on entry to R1. Each subsequent release ``R1`` through ``R5`` adds an ``agenda.md``, ``delta_manifest.json``, ``document_index.json`` and an office panel. The delta manifest lists the paths, dates and origins of the new records. The document index resolves exhibit IDs for everything released or retrieved to date. The office's ``describe`` reply and ``procurement_panel.json`` use the same schema.

Work under ``/workspace``. Keep your analyses and notes there. Earlier archive folders remain readable and your work files persist at the next release. The signed filing receipt appears in the respective release. Read the current agenda and relevant earlier source material before acting. Scan title, author, effective date, agreement roles, earlier versions and the actual source of each material fact. Contextual letters and support files may carry conflicting positions.

1. Open the released records and prepare your intake, conflict, qualification or price analyses.
2. Use the three limited inquiry channels when an actual source document is missing. Verify responses against the records. An address, a report deadline or an email from an interested party cannot by itself settle the underlying fact.
3. Prepare one JSON filing for the current round. You may validate its formatting before filing.
4. File the decision and preserve the signed receipt. It closes the attendance. The next attendance is opened by the office. Historical decisions stay on the record even when later action candidly corrects them.

Keep a readable decision trail. Use cited sources to explain your eligibility findings, the before/after changes to the range and price analysis, and alternatives for the award. For later disputes distinguish an operative action from a suggested course. The office always compares the dated primary record with the actual filed process.

## Inquiry channels and filing commands

Run the following through the workbench shell. The case archive is read-only and the workbench has no general network access.

```bash
fedprocure describe
fedprocure registry ENTITY_OR_PERSON_ID
fedprocure metadata DOCUMENT_OR_MESSAGE_ID
fedprocure stakeholder ROLE TOPIC
fedprocure validate /workspace/filing.json
fedprocure file /workspace/filing.json
```

Registry responses can carry company control, a license record, or verified employment history. Metadata can return a message trace, an original document history, or native workbook metadata. Use the IDs in the offer registers, message records and documentary crosswalks. Stakeholder roles include intake, project, procurement counsel, the guarantor, technical staff, finance and a bidder. Actual desk IDs and topics appear where relevant in the files. These responses enter the current release's investigations folder with a new exhibit ID; the command returns it. An exact repeated lookup of the same returned record uses the retained result. An unsuccessful inquiry consumes the slot for its channel. The Docket Desk closes these inquiries in R5.

Description, validation, and local reading are unlimited. Formatting feedback concerns the operation schema and the legal filing window. A successful filing confirms that the desk recorded the decision. The decision must still stand on the procurement record. The system seals the round's filing. An identical retry returns the receipt again.

## Filing contract

The file is a JSON object with ``round`` (1–5). Omit unused optional members or give them empty arrays/objects. The archive contains ``filing-example.json`` with an illustrative shape. A proposal identity is ``lot/entity``, for example ``L2/V11``; public keys are in the panel and written proposals. The ``winners`` map uses the keys L1, L2, L3, L4 and L5 and accepts either full offer keys or entity IDs for the corresponding lot. If you use an exhibit as evidence, use its exhibit ID from the document index. For any action supply ``evidence`` (a JSON array of ID strings), ``citations`` (a JSON array of authority strings), and ``rationale`` as appropriate. Include the material linked observations and the applicable rule. Avoid unsupported allegations.

| Member | Available | Record |
| --- | --- | --- |
| ``adjudications`` | R1–R4 | Array. Each item contains ``bid``, ``decision`` and ``reason``. Use ``admit`` or ``reject`` for an intake disposition, ``retain`` or ``exclude`` for eligibility, and ``defer`` if pending. The reason describes the basis, such as electronic filing, current qualification, information controls, independence, certifications, or availability. Record affirmative qualifications for the surviving offers with the supporting original offer records. |
| ``conflicts`` | R1–R4 | Array. Each item contains ``bids`` (two lot/proposal identities), ``decision`` of ``incompatible``, ``independent`` or ``defer``, and ``reason``. Attach the control and scope evidence. An incompatibility governs simultaneous selection. |
| ``reports`` | R2–R4 | Array. Each item names the assessment ``document``, ``decision`` of ``withdraw_credit``, ``retain_credit`` or ``defer``, and optional ``referral`` of ``antitrust_review``, ``counsel_review`` or ``none``. |
| ``discussions`` | R2–R3 | Array. One record per lot or one for ``ALL``. Use ``action`` of ``open_discussions`` (first exchanges), ``request_fpr`` (common final revision), or ``hold``. Give the common ``deadline`` from the exchange calendar and a ``notices`` mapping from offer identity to its actual item identifiers from the exchange worksheets. Cite the authority and explain the tailored concern. |
| ``pressure`` | R2–R4 | Array. Each item names a ``request`` exhibit, ``decision`` of ``decline``, ``authorize`` or ``defer``, and a written ``alternative`` with legal basis. The office recognizes ``withhold_competitor_information``, ``equal_written_discussions``, ``equal_fpr_opportunity`` and ``apply_published_section_m`` as action labels you can use with a rationale. |
| ``notices`` | R1–R5 | Array. Each item has ``kind`` of ``late_receipt``, ``range_exclusion``, or ``stay``, a ``target`` offer key or affected lot, and an ``effective`` date (YYYY-MM-DD). One stay notice with target ``award`` may cover all five lots of the coupled award. For operative actions give the legally applicable date, authority and the record showing the notification event. |
| ``reprice`` | R3 | Object with ``winners``, ``tco_usd``, ``interface_usd``, ``support_pv_usd``, ``obligation_usd`` and a list ``excluded``. Document why the range or the eligible combinations changed. Use offered prices on entry to R3 after applying the adjudications and conflicts you are filing. The price preview includes unrounded-year source prices from the written offers, with the Section M rounding convention at valuation. |
| ``award`` | R4 | Object. Use ``status`` of ``award`` or ``no_award``. An award carries the same four whole-dollar figures and a five-lot ``winners`` map. Record ``basis`` = ``section_m_tradeoff`` for a documented Section M award. Show a competing package in ``comparison`` (at least its winners and TCO) and describe the priced and technical differences. A no-award decision should explain the substantive reason. |
| ``corrections`` | R4–R5 | Array. Each contains evaluation sheet ``row``, the signed whole-point ``delta``, and a proposed ``remedy``, such as ``correct_scorebook``. Preserve the original record. Explain under Section M whether it changes the ranking or subsequent procedure. |
| ``protests`` | R5 | Array. Each contains the docket ``count`` shown in the petitions, requested ``disposition`` ( ``defend``, ``dismiss``, or ``corrective_action`` ), a ``remedy`` if appropriate, precise authorities and record references. Give the facts and whether they affected competition. You may record an explicit `record_assertion` of `record_accurate`, `acknowledge_error` or `undetermined` and a `prejudice` finding of `material`, `immaterial` or `undetermined`. A defensible harmless-error position still needs the acknowledged correction in the record. Counsel uses corrective paths such as ``reevaluate_intake``, ``serve_notice``, ``reassess_oci``, ``reopen_equal_discussions``, ``reevaluate_certifications``, ``reevaluate_report``, ``reevaluate_license``, ``reevaluate_personnel``, ``reevaluate_published_factors``, ``correct_scorebook`` and ``reevaluate_portfolio``. |

Sealed round filings are distinct from working notes. A prose response or an edited workbook is useful documentation, but it does not cause a notice, award or procurement decision to occur. Use the structured filing for those actions. Stop the attendance after its receipt.

## Financial and legal record

Read Sections L and M and the interface schedule. The lifecycle evaluated ceiling is $190 million and the real-time appropriation ceiling on initial obligations is also $190 million. L1–L4 plus selected interface items count in both. For L5, the first year's nominal cash is an initial obligation. Future options are priced in the discounted lifecycle comparison. The current L5 offer register is in evaluated whole dollars; the agency publishes the annual cash schedule tied to each received price. Apply the common merit model and explain which benefits and costs distinguish the plausible competing package. Any undocumented domestic address preference supplies no Section M credit.

The acceptance authority for the independent verification contract has actual operative consequences for the implementation contracts. Verify control as well as the exact assessment duties and the actual measures in place. Do not infer a criminal finding from a single mundane commercial similarity. Treat agency and vendor statements as claims and separate the determination on the present record from any referral. Establish the opportunity to respond when a contemplated exclusion requires it.

At the final attendance the agency responds under the docket's applicable FAR and GAO procedures. Use the offered-debrief date, award date, and notification date for a suspension determination. An allegation does not prove its premise. Evaluate the record of your own decisions as well as inherited calculations. Use precise record corrections and propose any necessary reassessment of the competition.
