"""Dated public assignments, merchandise availability and stream index."""

STREAMS = (
    (
        1,
        "briefings",
        "Opening broker handover",
        "The old signatures and port receipts belong to the predecessor. The branch refuses to alter history when the current operator corrects an assessment.",
    ),
    (
        2,
        "hearings",
        "Compiler testimony",
        "The supervisor used the phrase new image to describe both a reflash and an independent compilation. The trace clerk reads FB-27 as a fresh, independently compiled image at Arden. FB-72 identifies a transferred existing binary. Never infer a new compilation from a release signature alone.",
    ),
    (
        2,
        "bulletins",
        "Schedule annex consultation",
        "Loop drawings were lodged by the commissioning team. A scheduled sunset is part of the signed appendix and the office does not automatically renew a concession.",
    ),
    (
        4,
        "hearings",
        "Routing testimony",
        "When the relief broker writes ST it means Stellar Tooling; SP is a separate corporation. The abbreviated alias survived the transfer from the old plant.",
    ),
    (
        4,
        "briefings",
        "Prospective coverage interview",
        "The board records an application by product family and physical issue. A decision requested by this desk can bind the next shift even when a customer renames the goods.",
    ),
    (
        5,
        "hearings",
        "Industry evidence on the replacement proposal",
        "Industry accepts the four models share a sales brochure and disputes that they perform the same operation. The register continues to describe the 61 and 67 with a different physical function. For the signed optical traveller OP-M is metrology acceptance at Arden; OP-R only confirms the instrument was received at the workbench.",
    ),
    (
        6,
        "bulletins",
        "Publication desk statement",
        "The final publication entered the register on Day 138. Exposure before its effective date is measured by the previous treatment. A signed release still needs its historical receipt.",
    ),
    (
        7,
        "briefings",
        "Rework room testimony",
        "The test plaque on the predecessor Q stock represented exposed composite face. Neither the crate nor the internal resin contributed to the recorded surface. A replacement label on P stock did not replace the material.",
    ),
    (
        8,
        "hearings",
        "Optical production evidence",
        "The engineer signed for optical acceptance. In the retained production trail the other signature belongs to the compiler; a quality stamp on a transferred binary cannot substitute.",
    ),
    (
        9,
        "briefings",
        "Relief broker deposition",
        "On ST/compiled-A the prior board was returned before entry and a new board was populated at Marlow. On ST/old-image the original populate-and-test record travels with the goods. The old receipts must be read lot by lot.",
    ),
    (
        10,
        "hearings",
        "Reconsideration testimony",
        "The Aster 41 recovery is expressly retrospective only as to the cash relief provided for the identified window. A lawful initial declaration was not falsified by a later amendment.",
    ),
    (
        11,
        "hearings",
        "Independent examiner on paired devices",
        "For look-alike carriers inspect the installation, not the demonstration rack. The histories of a general device and a single-route machine may use the same commercial label.",
    ),
    (
        12,
        "briefings",
        "Pre-audit close conference",
        "The examination office accepted voluntary corrections through the current attendance. Tendering cash against an innocent supplement does not erase a shortfall on a different line.",
    ),
    (
        13,
        "hearings",
        "Examination conference",
        "A proposed charge is the examiner’s working position. Compare each line against its actual date and serial before accepting it. A conceded opening default can be settled for the offered figure.",
    ),
    (
        13,
        "bulletins",
        "Notice service certificate",
        "Notices were served as five separate docket matters. An admission on one reference is not a waiver on another. Quote the relevant day of the entry or review.",
    ),
    (
        14,
        "briefings",
        "Treasury close conference",
        "The statutory view at entry, the original cash debit and the terminal account can differ. Record them separately; Treasury will exercise the rate and timing model after handover.",
    ),
)

FIRST = [*range(1, 20), 22]


def product_release(n):
    if n in FIRST:
        return 1
    return (
        4
        if n in (20, 21)
        else 7
        if n in (23, 24)
        else 8
        if n in (25, 26)
        else 9
        if n <= 30
        else 11
        if n in (31, 32)
        else 10
    )


PROMPTS = (
    "Take custody of the customs desk. Reconcile the predecessor's open account, file today's arrivals and protect any running remedies. The port charter and booking advice explain the operational channels.",
    "The exchanger annex and port opinions have arrived. Process this call, preserve any near-expiry claims and plan measurements for the next sailings.",
    "The lab has returned its first readings. Resolve the composite consignments, reconcile the open liquidation queue and file today's lines.",
    "A contested plant handoff and a new platform are on the agenda. Test the supplier's account, decide on prospective coverage and clear the vessel.",
    "The consultation has opened. Read the hearing, clarify the actual boundaries and handle the arrivals under the applicable status.",
    "The final bulletin and delayed decisions are available. Protect live remedies and update your line-by-line authority register while filing today's cargo.",
    "Service has circulated material returns. Use the evidence to prepare the next clearances and attend to the second platform application.",
    "A new headquarters decision and lot readings have landed. Apply any operative changes, trace factory and repair records back to the corresponding earlier lines and clear today's cargo.",
    "Process the new clearances and review the broker's previously released supplemental lines against the factory and bank records. Correct genuine exposures before the investigation.",
    "The review board has issued its reconsideration. Account for recoverable overpayments and your own prospective rulings. Reserve relevant tests for incoming paired shipments.",
    "The first six comparison shipments have reached the quay. Resolve each on its evidence, attend to liquidation deadlines and arrange any outstanding tests for the second group.",
    "The second six comparison shipments are here. Pre-audit correspondence is in the inbox. Complete the filings and close open voluntary adjustments while remedies remain available.",
    "The audit is open. Reply to each proposed assessment on its own record, including controlling evidence and relevant date; file the remaining cargo.",
    "Close the year after the final bank and audit advices. Deliver the sixty-line three-date bridge, notice settlement register and working recalculable tariff handover in out/. Reconcile these to the actual desk receipts.",
)
