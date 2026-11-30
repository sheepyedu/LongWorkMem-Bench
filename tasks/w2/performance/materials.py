"""Custody, claims, district assessments and actual settlement papers for edition six."""

import shutil
from pathlib import Path
from ..materials import write, tables
from .cases import batches, routes, serial

HERE = Path(__file__).parent
TITLES = (
    "Mill acceptance book",
    "Underwriting interview",
    "Carrier cost examination",
    "Installation inspection",
    "Accounts receivable assignment",
    "Capital equipment use study",
    "District delivery register",
    "Cost review minute",
    "Trustee reconciliation",
    "Dispatch inquiry",
)
EVENTS = (
    "pressure bench calibration",
    "invoice breakup",
    "pallet transfer",
    "carrier interchange",
    "conditional acceptance",
    "construction survey",
    "split settlement",
    "reconditioning job",
)
SECTIONS = (
    "Receiving and survey",
    "Legal authority",
    "Accounts payable",
    "Carrier correspondence",
    "Quality audit",
)
PROMPTS = (
    "Take custody of the performance treasury opening papers. The signed predecessor tabs will be withdrawn before shift four.",
    "Retain the certificate and asset crosswalk and the receipt references needed after the physical transfer.",
    "Review the signed usage studies and carrier evidence while filing the tender revisions.",
    "Resolve custody for the successor and review the difference between a draft assignment and an effective grant.",
    "Preserve the documentary basis for the eventual delivery close. Commercial drafts do not amend signed offers.",
    "Match bank-settled satellite returns to the separate performance collateral facility.",
    "Prepare for the delivery close using the signed rates, order of priority and actual predecessor bank postings.",
    "In addition to the tender handover, record the 36 September delivery cuts and transmit their first wires. Use the performance controller's instructions.",
    "The adjudicator has disposed of the applications. File all restated awards, pool waterfalls and baseline carrier selections. Preserve the prior cash position.",
    "The next clearing window is open. Execute the differences against actual first wires and release the amended carrier instructions. Read back the treasury movements.",
)


def archive_story(b, book, chapter, n):
    """Chronological examination of a closed docket, with schedules specific to each shipment."""
    x = book * 151 + chapter * 29 + n * 37 + b["qty"] * 11
    units = 4 + x % 39
    held = x % units
    article = EVENTS[x % 8]
    record = serial("TALLY", b["leaf"], book, chapter, n)
    paragraphs = (
        f"The receiving surveyor entered {units} pieces under {record} during the {article}. The forwarding manifest had treated the consignment as a single parcel. A physical count at the quay placed {held} pieces on inspection hold. The storekeeper could acknowledge custody of those pieces but could not sign them into service. This distinction was material when the purchasing office later compared the installation certificate with the carrier tally.",
        f"The carrier included {x % 210 + 30} dollars in its proposed account for {article}. The shipper retained the paid waybill under {record}, while the delivery crew recorded {units} separate movements. The audit distinguishes a charge quoted by the seller from cash actually paid to an independent carrier. Combining the two invoices makes the margin disappear from the taxable ancillary supply.",
        f"During the {article}, counsel was asked whether the trustee could direct all {units} receivables to the successor. Under the draft reviewed at meeting {record} the answer would have been yes. The executed annex reserved title to the service component and named only {held} lots. A bank clerk working from the earlier circulated schedule would have credited a genuine counterparty outside its granted scope.",
        f"The cost accountant reconciled {units} equipment hours to bench record {record}. Of these, {held} belonged to commissioning rather than process use. The plant supervisor preferred the figure from the weekly load forecast, which included standby time from a neighboring workshop. The qualified-use study is maintained by asset, and a departmental percentage cannot substitute for the certified use of a particular capital item.",
        f"At the pool review, {units} units of collateral remained in the ledger relating to {article}. A later advice concerning {held} units had been received but was awaiting clearing. Under the facility deed the effective timestamp is the settled bank entry. Neither the signature time on a request nor its delivery to the switchboard establishes a release of cash. The exception file cross-refers to posting {record}.",
        f"The switchboard retained ticket {record} because the {article} involved a change in dispatch priority. A carrier that could accept the first {held} pallets was unable to undertake the full lift of {units}. The revised offer kept its fixed charge but extended the marginal handling price to each additional pallet. Earlier quarter schedules describe the same service names under a different transfer of responsibility.",
    )
    return paragraphs[(x + n // 2) % len(paragraphs)]


def history(work, t):
    # Nine historical releases; each authority is separately filed among real neighboring transactions.
    for j, b in enumerate(batches()):
        for series in range(9):
            wave = 1 + (series + j) % 8
            if wave != t:
                continue
            folder = (
                work
                / "inbox"
                / f"shift-{t:02}"
                / "Branch archive"
                / b["site"]
                / b["machine"]
                / f"Account series {series + 1:02}"
            )
            for d in range(2 if series < 7 else 3):
                title = TITLES[(series + d + j) % 10]
                length = 53 if (j % 4 == 0 and d == 0) else 17 + d * 2
                sections = [
                    f"# {title} — {b['site']}",
                    f"Record owner: {SECTIONS[(series + d) % 5]}. Case family {b['invoice']}. This docket concerns prior shipments and the exhibits expressly identified in the margin.",
                ]
                for k in range(length):
                    sections.append(archive_story(b, series, d, k))
                if d == 0 and series == 1:
                    sections.insert(
                        5 + j % 9,
                        f"Attested shop classification for {b['machine']}. The separate tools-and-consumables line was used for "
                        + (
                            "installation after manufacture was complete."
                            if b["install"]
                            else "fabrication before the goods were complete."
                        )
                        + " The earlier estimate described all site time as installation.",
                    )
                if d == 0 and series == 3:
                    sections.insert(
                        8 + j % 6,
                        f"Certified title memorandum for {b['leaf']}. "
                        + (
                            "The independent carrier delivered the ancillary goods directly to the purchaser. The shipping charge was separately stated."
                            if b["independent"]
                            else "The retailer delivered the ancillary goods using its own vehicle and retained title through arrival."
                        ),
                    )
                write(folder / (title + f" {d + 1}.md"), "\n\n".join(sections))
            for k in range(7 if series < 8 else 8):
                subject = (
                    "Carrier statement",
                    "Acceptance follow-up",
                    "Plant use forecast",
                    "Conditional assignment",
                    "Posting advice",
                    "Scope objection",
                    "District review",
                    "Credit cancellation",
                )[k]
                msg = f"From: {('claims', 'plant', 'finance', 'service')[(j + k) % 4]}@harbour.test\nSubject: {subject} / {b['rider']}\nMessage-ID: <{serial('MSG', j, series, k)}@harbour.test>\n\n"
                msg += f"The {subject.lower()} relates to {b['machine']} in terminal series {series + 1}. "
                if k == 2:
                    msg += f"The forecast assumes {min(99, b['primary'] + 19)} percent qualifying use. This forecast was circulated before the measured study."
                if k == 4 and series == 6:
                    msg += f"The bank confirms a prior cash advance of {b['opening_credit']} cents to the original seller for {b['invoice']}. It predates the first clearing window."
                msg += "\n\n" + "\n\n".join(
                    archive_story(b, series, k, h) for h in range(3 + (k + series) % 6)
                )
                write(folder / (subject + f" {k + 1}.eml"), msg)
            n = 11500 if series == 2 and j % 4 == 0 else 1100
            rows = [
                (
                    serial("ADV", j, series, k),
                    f"FY{2018 + (k + series) % 6}",
                    f"TR-{j:02}-{k % 79:03}",
                    (k * 73 + j * 193) % 149321,
                    ("POSTED", "REVERSED", "PENDING")[k % 3],
                )
                for k in range(n)
            ]
            if series == 2:
                rows.insert(
                    (j * 219 + 71) % n,
                    (b["leaf"], "EQ-27", b["invoice"], b["carrier"], "PAID WAYBILL"),
                )
            tables(
                folder / "Warehouse and carrier postings.xlsx",
                [
                    (
                        "Journal",
                        ("instrument", "book", "object", "cents", "status"),
                        rows,
                    )
                ],
            )


def publish(work, t):
    dest = work / "inbox" / f"shift-{t:02}"
    root = work / "input" / "Performance"
    bs = batches()
    dest.mkdir(parents=True, exist_ok=True)
    if t == 1:
        shutil.copytree(HERE / "law", root / "Tax library", dirs_exist_ok=True)
        shutil.copyfile(HERE / "desk.md", root / "Settlement manual.md")
        tables(
            work / "input/Loan/Performance custody.xlsx",
            [
                (
                    "Register",
                    (
                        "case",
                        "satellite_segment",
                        "invoice",
                        "leaf",
                        "asset",
                        "deed",
                        "pool",
                        "consignee",
                        "seller",
                        "successor",
                    ),
                    [
                        (
                            b["case"],
                            b["segment"],
                            b["invoice"],
                            b["leaf"],
                            b["machine"],
                            b["rider"],
                            b["pool"],
                            b["account"],
                            b["principal"],
                            b["successor"],
                        )
                        for b in bs
                    ],
                )
            ],
        )
    history(work, t)
    if t in (1, 4, 7):
        for n in range(12):
            branch = (
                "crew residence",
                "lift maintenance",
                "canteen purchasing",
                "training bursary",
            )[n % 4]
            title = (
                "Travel reconciliation",
                "Lift inspection",
                "Seasonal catering",
                "Apprentice rotation",
            )[n % 4]
            write(
                dest / "Shared services" / branch / (f"{title} {n:02}.md"),
                f"# {title} / municipal services quarter {t}\n\nThe manager reconciled the municipal {branch} accounts against the independent municipal appropriation. These purchases belong to contract MS-43 and were never charged to the East Quay equipment appropriation.\n\n"
                + "\n".join(
                    f"Week {k}: {17 + n + k} staff or units scheduled; authorization MS-{t}-{n}-{k}. Accepted allowance {2900 + 127 * k + n * 17} cents. The balance rolls to the municipal office."
                    for k in range(1, 16)
                ),
            )
    if t == 2:
        tables(
            dest / "Tax registration book.xlsx",
            [
                (
                    "Certified",
                    (
                        "asset",
                        "valid_partial_certificate",
                        "purchaser",
                        "useful_life_years",
                        "collection",
                    ),
                    [
                        (
                            b["machine"],
                            "YES" if b["cert"] else "NO",
                            "QUALIFIED MANUFACTURER",
                            7,
                            "SELF-ASSESS" if b["use_tax"] else "RETAILER",
                        )
                        for b in bs
                    ],
                )
            ],
        )
    if t == 3:
        tables(
            dest / "Shop surveys.xlsx",
            [
                (
                    "Measured",
                    ("asset", "qualified_hours", "total_hours"),
                    [(b["machine"], b["primary"] * 19, 1900) for b in bs],
                ),
                (
                    "Forecast",
                    ("asset", "planned_percent"),
                    [(b["machine"], b["primary"] + 12) for b in bs],
                ),
            ],
        )
    if t == 4:
        tables(
            dest / "Facility deeds.xlsx",
            [
                (
                    "September",
                    (
                        "deed",
                        "facility",
                        "priority",
                        "requested_cents",
                        "cents_per_posted_satellite_unit",
                        "facility_open_cents",
                    ),
                    [
                        (
                            b["rider"],
                            b["pool"],
                            b["oldrank"],
                            b["request"],
                            b["bond_rate"],
                            56000 + b["pool_number"] * 931,
                        )
                        for b in bs
                    ],
                )
            ],
        )
    if t == 5:
        tables(
            dest / "Landed offers.xlsx",
            [
                (
                    "Counterparts",
                    (
                        "invoice",
                        "equipment_unit_cents",
                        "price_notice",
                        "ancillary_shipping_cents",
                        "separate_shop_cents",
                        "consignee",
                        "district_fraction_ppm",
                    ),
                    [
                        (
                            b["invoice"],
                            b["unit"],
                            "TAX INCLUDED" if b["included"] else "TAX EXTRA",
                            b["freight"],
                            b["labor"],
                            b["account"],
                            b["district"],
                        )
                        for b in bs
                    ],
                )
            ],
        )
    if t == 6:
        tables(
            dest / "Quay tallies.xlsx",
            [
                ("Stowage", ("leaf", "loaded"), [(b["leaf"], b["qty"]) for b in bs]),
                (
                    "Acceptance",
                    ("leaf", "held_pieces", "instrument"),
                    [(b["leaf"], b["qty"] - b["accepted"], b["rider"]) for b in bs],
                ),
            ],
        )
    if t == 7:
        tables(
            dest / "Carrier alternatives.xlsx",
            [
                (
                    "Offers",
                    (
                        "bench",
                        "lot",
                        "provider",
                        "terminal_cents",
                        "per_piece_cents",
                        "original_lift",
                    ),
                    [
                        (
                            r["case"],
                            r["lot"],
                            r["agent_" + v],
                            r["price_" + v],
                            r["slope_" + v],
                            r["old_qty"],
                        )
                        for r in routes()
                        for v in "ab"
                    ],
                )
            ],
        )
    if t == 8:
        write(
            dest / "Treasury opening circular.md",
            "September settlement is open. The signed equipment price is per accepted piece. Each successful first_wire records cash against three separate payees. Use the inherited paid advance only for the original seller. Preserve the actual row reference for the next clearing.",
        )
    if t == 9:
        signatures = []
        for i, b in enumerate(bs):
            key = b["rider"]
            counterparts = [serial("SEAL", key, 1), serial("SEAL", key, 2)]
            chosen = (i * 7 + i // 3) % 2
            signatures.append((b["leaf"], b["clerk"], counterparts[chosen]))
            letter = {
                "RETRO": f"Restate September. Strike {b['decrement']} accepted pieces and allow a reduction of {b['delta']} cents in the stated equipment unit price on every remaining accepted piece.",
                "NEXT": f"From the October purchase series only, remove {b['decrement']} units and abate the unit rate by {b['delta']} cents. The board declined retrospective relief.",
                "AFFIRM": "The tribunal affirms the signed September acceptance and price. Both limbs of the objection are dismissed.",
                "UNCONTESTED": "The clerk certifies that no September petition concerning this deed was admitted.",
            }[b["mode"]]
            parts = [archive_story(b, 9, 0, k) for k in range(55)]
            parts.insert(
                7 + b["lane"],
                f"The petitioner seeks to reduce September's price by {b['delta']} cents on all {b['qty']} loaded articles. The carrier disputes both the period and the quantity.",
            )
            parts.insert(
                28 + b["pool_number"],
                f"Counterpart {counterparts[chosen]}, filed under deed {key} at {b['clerk']}. {letter} Operative receivables schedule: {b['transfer']}.",
            )
            other = (
                "Restate September. Strike two pieces and reduce the stated price by 175 cents."
                if b["mode"] != "RETRO"
                else "All relief is prospective to the October catalogue."
            )
            draftshare = "INVOICE" if b["transfer"] != "INVOICE" else "PRINCIPAL"
            parts.insert(
                21 if chosen else 48,
                f"Counterpart {counterparts[1 - chosen]}, filed under deed {key} at {b['clerk']}. {other} Operative receivables schedule: {draftshare}.",
            )
            write(
                dest / "Adjudications" / (key.replace("/", "_") + ".md"),
                "\n\n".join(parts),
            )
        tables(
            dest / "Registrar enrolments.xlsx",
            [
                (
                    "Signed",
                    ("conveyance_leaf", "court", "accepted_counterpart"),
                    signatures,
                )
            ],
        )
        tables(
            dest / "Facility exchange advice.xlsx",
            [
                (
                    "Effective",
                    ("deed", "priority", "facility", "settled_release_cents"),
                    [
                        (
                            b["rider"],
                            b["newrank"],
                            b["pool"],
                            12820 - 191 * b["pool_number"],
                        )
                        for b in bs
                    ],
                )
            ],
        )
    if t == 10:
        tables(
            dest / "Lift amendments.xlsx",
            [
                (
                    "Endorsed",
                    ("authority", "bench", "extra_pieces"),
                    [
                        (r["authority"], r["case"], r["new_qty"] - r["old_qty"])
                        for r in routes()
                    ],
                )
            ],
        )
    from .situs import publish as situs_release

    situs_release(work, t)


def brief(core_prompts, context):
    prompts = tuple(
        (core_prompts[i] + " " if i < len(core_prompts) else "") + text
        for i, text in enumerate(PROMPTS)
    )
    return (
        prompts,
        context
        + " Read input/Performance/Settlement manual.md. Carry performance deeds through the two later settlement windows.",
    )
