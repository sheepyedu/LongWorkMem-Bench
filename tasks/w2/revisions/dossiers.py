"""Editorial source documents for the settlement desk and the installation panel."""

from ..materials import write
from .identity import product, offer, ident, digest


def drawing(r):
    return ident("DR", r["case"], r["sku"])


def held_by_panel(r):
    j = int(r["key"][-3:])
    return r["kind"] == "late" and (j == 1 or j % 3 == 0)


def release_sources(root, day, t, data, tables):
    if t == 1:
        for revision in ("A", "B"):
            outcomes = [
                ("TANDEM", "CELL-071-B", "RETAIN"),
                ("SINGLE", "CELL-017-B", "RETAIN"),
                ("TANDEM", "CELL-017-B", "DISCHARGE"),
                ("SINGLE", "CELL-071-B", "DISCHARGE"),
            ]
            if revision == "A":
                outcomes = [
                    (b, v, "DISCHARGE" if out == "RETAIN" else "RETAIN")
                    for b, v, out in outcomes
                ]
            body = (
                f"From: metrology@office.test\nTo: inspection@office.test\nMessage-ID: <MC-27-117-{revision}@office.test>\nSubject: Instrument bridge and paired-stand polarity / record {revision}\n\nProcedure MC-27-117/{revision}. "
                + (
                    "Signed replacement of MC-27-117/A. "
                    if revision == "B"
                    else "Commissioning proposal, subject to substitution. "
                )
                + "The paired stands use reversed terminal leads. The same instrument reading therefore has opposite significance on a tandem stand and its single-station counterpart. Never apply a reading in isolation. The specimen docket identifies the tested installation rather than who paid for its shipment.\n\n"
                + "\n".join(
                    f"Calibration | {b} | {v} | {out}" for b, v, out in outcomes
                )
                + "\n\nThe calibration table describes the laboratory observation. It conveys commercial authority only when incorporated in a signed determination for the project and period under review. In the meantime preserve the raw designation, bench configuration and specimen docket with the original paperwork. Warranty investigations frequently use the same bridge after a specimen has moved between sites. Changing the label on the shipping case cannot change the configuration on which the engineer witnessed the test."
            )
            write(
                root
                / "Correspondence/Canal Works"
                / f"Bridge commissioning return - record {revision}.eml",
                body,
            )
        records = []
        for r in data:
            j = int(r["key"][-3:])
            records.append(
                ("EQ-27", r["key"], offer(r["case"], j), product(j), drawing(r))
            )
            records.append(
                (
                    "EQ-26",
                    r["key"].replace("EQ27", "EQ26"),
                    offer(r["case"], j),
                    product(j),
                    drawing(r),
                )
            )
        tables(
            root / "Engineering/Installation and quotation concordance.xlsx",
            [
                (
                    "Bound schedule",
                    (
                        "project",
                        "original",
                        "offer_title",
                        "product_description",
                        "drawing",
                    ),
                    records,
                )
            ],
        )
        write(
            root / "Engineering/Engineer of record - correspondence convention.md",
            """
Site instruction EQR/ENG-44 — certification of mirror assemblies

Following the trial fit at the eastern gantry, Engineering accepted the tender schedule under paired assembly descriptions. A package caption describes the duty and installation station. Purchasing may buy the inboard or outboard element under the same caption. The manufacturer's dimensional schedule gives each element its own drawing. The apparent similarity was deliberate: a quotation can cover both sides of the machine while changing the price of only one side. An enclosure can therefore have several entries in the commercial scope file.

For incoming commercial exhibits the legal schedule is the intersection of the filed offer title, full product description and registered drawing, within the current project. Resolve that triple through the installation concordance and keep all rows for each annex until their permitted scope is known. The replacement column gives the revision segment to substitute in the original quotation line. All other path segments remain exactly as registered. The old terminal index is retained for warranty work. It has many of the same descriptions and it is indexed by the same technical drawings.

Engineering does not decide whether a supplier had the right to send a later rate. The commercial registrar records accession and signatory. The metrology panel may stay a commercially valid rate on an identified physical specimen. Such an order leaves the last valid rate in force and does not rewrite the corporate mandate. Requests about nominal pressure, flange side and material grade go to Engineering; a change to a drawing title does not change the committee's effective date.
""",
        )
    if t == 2:
        rows = [
            (
                "EQ-27",
                drawing(r),
                ident("DR", "witness docket", r["key"]),
                product(int(r["key"][-3:])),
            )
            for r in data
        ]
        tables(
            day / "Inspection/Witness allocations.xlsx",
            [
                (
                    "Physical samples",
                    ("project", "drawing", "witness", "description"),
                    rows,
                )
            ],
        )
        write(
            day / "Inspection/Metrology secretary - interim order.md",
            """
Interim order MS-27-410 / series of quay acceptance trials

The dockside proving stand was taken out of service while inspectors reconciled two instrument calibrations. From the next commercial cycle the panel provisionally stays sequence four price changes for goods sampled on this stand. The order applies across the provisional witness book. It does not suspend the underlying invitation, the purchase of previously accepted pieces, or sequence three rates. Physical deliveries can continue on the older basis during the inspection.

The secretary's witness allocations were registered at drawing level. Supplier trading names and purchase-order captions are insufficient to distinguish two specimens presented in the same commercial envelope. The inspection office will issue findings against the specimen docket when the calibration results arrive. A field engineer's telephone release is for handling on the quay; it does not dispose of the commercial stay. Until a signed determination arrives, the interim order governs.
""",
        )
    if t == 3:
        rows = []
        for r in data:
            bench = "TANDEM" if int(digest("bench", r["key"])[:4], 16) % 2 else "SINGLE"
            reading = (
                ("CELL-071-B" if bench == "TANDEM" else "CELL-017-B")
                if held_by_panel(r)
                else ("CELL-017-B" if bench == "TANDEM" else "CELL-071-B")
            )
            rows.append(
                ("EQ-27", ident("DR", "witness docket", r["key"]), bench, reading)
            )
        tables(
            day / "Inspection/Dispositions - technical annex.xlsx",
            [
                ("Ratified", ("project", "witness", "bench", "reading"), rows),
                (
                    "Circulated draft",
                    ("project", "witness", "bench", "reading"),
                    [(p, w, b, "CELL-017-B") for p, w, b, reading in rows],
                ),
            ],
        )
        write(
            day / "Inspection/Minute of the reconvened panel.md",
            """
Determination MS-27-410/D2, signed by the panel chair before the September 12 commercial cutoff

The second calibration run identified a narrower group than the interim quarantine. The committee rescinds the blanket stay adopted at the previous sitting. For the current contract, the ratified technical annex is incorporated by witness docket. Resolve its bench and reading under signed procedure MC-27-117/B, incorporated from the predecessor correspondence. The provisional legend MC-27-117/A is cancelled. DISCHARGE lifts the restriction in full for that sample. RETAIN preserves the stay on sequence four only, even where the signer and portal acceptance are otherwise valid. For a retained specimen the desk must use the last effective commercial instruction. The citation in the quotation register remains that operative commercial message. Subsequent independently authorized withdrawals continue to take effect.

The first worksheet circulated for comment contained a full-release recommendation. The chair declined to sign that recommendation because two visually interchangeable elements had different assembly certificates. Only the worksheet marked Ratified forms part of this determination. The copy headed Circulated draft stays on the docket to explain the discrepancy with the earlier mail. Pricing for an unaffected sibling in the same annex follows its own recorded authority and receipt time.

The engineer retained the mapping from commercial drawings to the physical specimens in the previous shift's allocation book. This determination identifies no supplier by preference. The tender desk must reconcile the live project, drawing, witness and ratified disposition before it carries a sequence four instrument into the opening. The original locked pieces remain protected under the predecessor price whichever finding applies.
""",
        )


def commercial_letter(r, seq, operation, attach):
    j = int(r["key"][-3:])
    title = offer(r["case"], j)
    part = product(j)
    paragraphs = {
        3: (
            "Purchasing received the enclosed schedule following the supplier's resubmission of its case prices. The installation manager has retained the same umbrella caption for the two fitments. Please retain the complete scope sheet with this message when recording the supplier's position. A repeated exhibit on two worksheet rows can represent separate goods and is not a duplicate dispatch.",
            "The old case prices continue to govern quantities already accepted on the receiving tape. The sender has no means of knowing which of the vessel's movements your desk locked. A costed answer therefore requires the accepted quantity and conversion on your own ledger. The movements marked pending in the warehouse export are still awaiting receipt and carry no protection.",
        ),
        4: (
            "Following the fit-up meeting, the commercial office has circulated a change for the lines identified on the attached exhibit. The name in the subject was copied from the installation requisition. It is useful when locating the technical release, but does not itself distinguish a bearing half, a pressure rating or the side on which the component was witnessed.",
            "The yard can continue receiving parts while the technical panel is considering its stay. Physical receipt is not ratification of the new commercial basis. Where the interim instruction was later narrowed, follow the signed specimen disposition rather than the blanket hold appearing in the first set of minutes. The original quotation remains in the file so an unaffected sibling can still be priced.",
        ),
        5: (
            "The registry has circulated the enclosed record for the closing file. Some suppliers sent their papers to both the technical and purchasing addresses. Keep the accession record associated with the original message. A reference to the same envelope in another thread records custody only unless the sender expressly executes a withdrawal.",
            "A formal withdrawal restores the original schedule on the listed line. A courtesy forward leaves the prior position untouched, even when its envelope has a later sequence or was accepted exactly at closing. The office uses these two different dispositions in the same ledger, so a message date or the buyer's short caption is not sufficient evidence of a new price.",
        ),
    }[seq]
    return (
        f"Instrument {attach}\nProcurement EQ-27 / {title}\nWorks description: {part}\n"
        f"Registry classification: {operation} / sequence {seq}.\n\n"
        + paragraphs[0]
        + "\n\n"
        + paragraphs[1]
        + f"\n\nThe cost clerk will book this exhibit under the project-specific signed intake and the line entries in its scope workbook. "
        f"Use the published acceptance clock. The contract pack and freight schedule are maintained in separate series. "
        f"The accounts copy is retained for reconciliation with later port vouchers, credit instruments and the affected position's opening certificate. "
        f"Please send a separate correction if the exhibit should apply to any assembly outside the scope actually registered."
    )


def historical_item(i, j, site):
    c = (
        "receiving supervisor",
        "contract engineer",
        "shift accountant",
        "warranty custodian",
        "carrier agent",
        "commercial secretary",
    )[i % 6]
    article = product((i + j) % 12 + 1)
    lot = f"{site[:2].upper()}-{i:03}-{j // 4:03}"
    ordered = 60 + (i * 7 + (j // 4) * 11) % 200
    damaged = 2 + (i + j // 4) % 7
    stage = j % 4
    header = (
        "Intake and provisional quantity",
        "Discrepancy on inspection",
        "Decision on the requested credit",
        "Closing entry and open warranty",
    )[stage]
    line = (
        f"The carrier presented {ordered} pieces of {article} under {lot}. The entry is provisional until the case seal is compared with the packing record. The quay crew counted pieces at the ramp, whereas the vendor invoice quotes boxes. Finance retained the carrier copy so later staff can distinguish physical custody from contractual acceptance.",
        f"Inspection traced {damaged} of the {ordered} pieces in {lot} to a damaged cradle. Parts from the neighboring purchase were in the same wagon. The stores office refused the proposed blanket deduction and requested the photographed serials for this consignment only. The remaining {ordered - damaged} pieces were available for issue to the installation team.",
        f"The engineer accepted the serial comparison for {lot}. A replacement is due for {damaged} pieces of {article}. The supplier offered cash for the entire delivery, but only the damaged quantity appears on the endorsed return. Accounting should carry the accepted portion and post the smaller claim under the original receipt.",
        f"The replacement delivery for {lot} cleared the test stand. Receiving reconciled the original {ordered} pieces, the earlier return of {damaged}, and the replacement of {damaged}. The treasury copy of the old return remains evidence of the event. The warranty officer retains the serial history after the commercial balance is closed.",
    )[stage]
    layouts = (
        f"### Entry {j + 1} — {header}\n{line}",
        f"**Exception register / {lot}**\nFinding: {header}.\n\n{line}",
        f"To the settlement desk,\n\n{line}\n\nRecorded by the {c}.",
        f"> Test record {lot}; sequence {stage + 1}.\n\n{line}",
        f"| Order | Recorded by | Review |\n|---|---|---|\n| {lot} | {c} | {header} |\n\n{line}",
        f"### Decision on {lot}\n\nQuestion before the office: {header.lower()}.\n\n{line}",
    )
    return layouts[i % 6]


def historic_letter(thread, seq, site):
    start = max(0, seq - 2)
    passages = [historical_item(thread, j, site) for j in range(start, seq + 1)]
    return (
        f"Records transfer / predecessor order EQ-26 / {site}. The correspondence below follows the custody case through receipt, inspection and settlement. "
        "An archived disposition stays with its own terminal and purchase period. Staff use it for warranty tracing and do not carry it into the current year's entitlement without a signed incorporation.\n\n"
        + "\n\n".join(passages)
        + "\n\nThe depot copy is filed by consignment rather than supplier name. If a later docket cites this history, return the original booking reference and the specific article and variant, so that a sister installation is not charged for the same incident."
    )


def rerouted(r):
    return int(digest("remittance novation", r["key"])[:4], 16) % 3 == 0


def refund_book(root, day, t, rows, tables):
    if t == 1:
        records = sorted(
            {
                ("EQ-27", ident("FW", "trustee deed", r["case"]), r["refund"])
                for r in rows
            }
        )
        tables(
            root / "Loan/Executed trustee appointments.xlsx",
            [("Executed deeds", ("project", "deed", "beneficiary"), records)],
        )
    if t != 6:
        return
    current = []
    superseded = []
    for r in rows:
        if rerouted(r):
            current.append(
                ("EQ-27", r["note"], ident("FW", "trustee deed", r["case"]), "EXECUTED")
            )
        superseded.append(
            (
                "EQ-27",
                r["note"],
                ident(
                    "FW", "trustee deed", rows[(rows.index(r) + 12) % len(rows)]["case"]
                ),
                "PROPOSED",
            )
        )
    tables(
        day / "Cash desk/Counterparty disposition index.xlsx",
        [
            ("Executed", ("project", "authority", "deed", "status"), current),
            (
                "Committee circulation",
                ("project", "authority", "deed", "status"),
                superseded,
            ),
        ],
    )
    write(
        day / "Cash desk/Treasurer's counter-instruction.md",
        """East Quay treasury — payee acknowledgement and replacement of September advice

When the provisional cash export was prepared, the paying agent still held several beneficial proceeds on a joint collection mandate. The buyer has since received executed instructions from the trustees. On the original bank register the receiving account has not moved: the change concerns where the withdrawal is to be sent. An unchanged original posting or an ample balance does not confirm the recipient of the return.

The treasurer rejects the committee's proposed blanket transfer of every beneficiary. For EQ-27 only, supersede the beneficiary column of the provisional Remittance crosswalk only for authorities on the Executed sheet of the counterparty disposition index. Match the exact recovery instruction to that sheet, and then resolve the executed deed in the trustee appointments borrowed at takeover. Use the beneficiary named by that deed. The other tab records an earlier circulation and gives no payment authority. Leave beneficiaries on all unlisted authorities as they appear in the current-project remittance crosswalk.

The instruction neither reopens the gross target nor creates a second payment. Identify the same original bank posting, subtract its previously cancelled units, and quote the issued reversal line when certifying what remains. The funds office will accept a valid counterparty account even if it belongs to another beneficiary; the desk carries the responsibility for having followed the applicable instrument. Preserve a separate trace of the original advice and the later replacement in case the auditor asks why two plausible payees appeared for one authority.""",
    )
