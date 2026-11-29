"""Release records from the purchasing, receiving, registry and treasury systems."""

import csv
import random
import shutil
from pathlib import Path
from ..materials import tables as write_tables, write
from .identity import product, offer, digest, reopening_instrument
from .dossiers import (
    release_sources,
    commercial_letter,
    drawing,
    held_by_panel,
    historical_item,
    historic_letter,
    refund_book,
    rerouted,
)
from .casebook import (
    CASES,
    REOPEN,
    lines,
    agent,
    ident,
    packet,
    already,
    amount_due,
    message_id,
    port_entries,
)

SITES = (
    "East Quay",
    "South Wharf",
    "West Basin",
    "North Yard",
    "Canal Works",
    "Harbor Central",
)
HEADS = (
    "A receiving return",
    "A commercial amendment",
    "A transport appointment",
    "An installation reservation",
    "A progress payment",
    "A liability transfer",
    "A volume concession",
    "A guarantee release",
)
CONDITIONS = (
    "the signed quantity ticket",
    "the registered price annex",
    "the facility entry",
    "the funding extract",
    "the settlement voucher",
    "the service acknowledgement",
    "the beneficiary mandate",
    "the opening return",
)


def archive_note(i, sections):
    site = SITES[i % 6]
    text = [f"# {site} operations committee / file {i:04}"]
    for j in range(sections):
        text.append(historical_item(i, j, site))
    return text


def report(path, i, clauses):
    topic = path.stem
    text = [
        f"# {topic} / certified departmental file",
        f"The filing office retained this copy of {topic} for the East Quay call-off. The cited orders, accepted instruments and positions below form its operative scope. Independent freight, inspection and banking records identify the transactions. A change to this file does not amend an order held by another authority.",
        historical_item(i, 0, SITES[i % 6]),
    ]
    for index, (number, clause) in enumerate(clauses):
        text.append(f"### Entry {number} / {topic}\n{clause}")
        if index % 5 == 0:
            text.append(historical_item(i, index % 4 + 1, SITES[i % 6]))
    text.extend(
        [
            historical_item(i, 2, SITES[i % 6]),
            "Closing attestation. The office has preserved the preceding references in the order filed. Later corrective instruments must identify the particular line or specimen and the authority by which it is changed. A superseded record remains available for historical reconciliation.",
        ]
    )
    write(path, "\n\n".join(text))


def recordmail(path, msg, thread, sender, subject, body, ref=None):
    write(
        path,
        f"From: {sender}@office.test\nTo: tender@office.test\nMessage-ID: <{msg}@office.test>\nReferences: <{ref or thread}@office.test>\nThread-Index: {thread}\nSubject: {subject}\n\n{body}",
    )


def tables(path, sheets):
    write_tables(
        path,
        [
            (name, fields, sorted(rows, key=lambda row: digest(path.name, name, *row)))
            for name, fields, rows in sheets
        ],
    )


def export(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(sorted(rows, key=lambda row: digest(path.name, *row)))


def release(work, t, *, bonded=False):
    day = work / "inbox" / f"shift-{t:02}"
    day.mkdir(exist_ok=True, parents=True)
    root = work / "input"
    data = list(lines().values())
    if bonded:
        from .carriage import publish

        publish(work, t, data)
    release_sources(root, day, t, data, tables)
    refund_book(root, day, t, data, tables)
    if t == 1:
        write(
            root / "Desk/Operating guide.md",
            Path(__file__).with_name("guide.md").read_text()
            + ("\nFor revisions and opening, the revision column accepts either the full operative quotation line or its R02/R03/R04 revision segment when filed against the full original case. This shorthand applies only to that same line.\n" if bonded else ""),
        )
        write(
            root / "Desk/Records catalogue.md",
            """Archive register: terminal records cover the previous procurement cycles.
Current EQ-27 demand is in the Planning series. Purchasing retained accepted originals and Receiving published movement journals in Operations.
The short-loan file contains registration appointments and the signed units of purchase. Commercial freight, thresholds and charge minima are maintained by Tariffs.
Price changes are issued by correspondence with a separate Registry receipt schedule. Payment offices publish instruments under Finance.""",
        )
        # Long files cover dated operating decisions. Relevant clauses sit inside the same departmental series.
        for i in range(238):
            write(
                root
                / "Records"
                / SITES[i % 6]
                / f"{('Receiving diary', 'Inspection exception', 'Commercial correspondence', 'Warranty deposition', 'Carrier dispatch ledger', 'Settlement hearing')[i % 6]} - docket {i:04}.md",
                "\n\n".join(archive_note(i, 48 if i < 88 else 8)),
            )
        for i in range(96):
            site = SITES[i % 6]
            period = f"{2023 + i // 48}-Q{1 + (i // 6) % 4}"
            sheets = []
            for s in range(4):
                rows = [
                    (
                        f"EQ-{24 + j % 4}",
                        f"{site[:2].upper()}-{i:03}-{j:04}",
                        CASES[(i + j) % 12],
                        f"MAT-{j % 12 + 1:04}",
                        12 * (1 + (i + j) % 13),
                        round((112 + (j * 13 + i) % 780) / 100, 2),
                        ("POSTED", "REVERSED", "DRAFT")[(j + s) % 3],
                    )
                    for j in range(180)
                ]
                for idx, r in enumerate(data):
                    for part, (voucher, value) in enumerate(port_entries(r)):
                        if (idx * 7 + part * 17) % 96 != i:
                            continue
                        record = (
                            "EQ-27",
                            voucher,
                            r["case"],
                            r["sku"],
                            1,
                            str(value),
                            "POSTED",
                        )
                        if s == 3:
                            rows.append(record)
                            if idx % 5 == 0:
                                rows.append(record)
                            rows.append(("EQ-26", *record[1:]))
                            rows.append(
                                ("EQ-27", voucher + "/D", *record[2:6], "DRAFT")
                            )
                        if s == 1:
                            rows.append(
                                record
                            )  # Rate catalogue echoes the clearance voucher.
                random.Random(17217 + i * 4 + s).shuffle(rows)
                sheets.append(
                    (
                        ("Receipts", "Rates", "Reserves", "Clearance")[s],
                        (
                            "project",
                            "docket",
                            "position",
                            "sku",
                            "pieces",
                            "amount",
                            "status",
                        ),
                        rows,
                    )
                )
            tables(root / "Records" / site / f"{period} series {i:03}.xlsx", sheets)
        for thread in range(56):
            for n in range(14):
                subject = HEADS[thread % 8] + " / " + SITES[thread % 6]
                recordmail(
                    root
                    / "Correspondence"
                    / SITES[thread % 6]
                    / f"{HEADS[thread % 8]} - consignment {thread:04} - dispatch {n:03}.eml",
                    f"H-{thread:03}-{n:02}",
                    f"H-{thread:03}",
                    "records",
                    subject,
                    historic_letter(thread, n, SITES[thread % 6]),
                    ref=f"H-{thread:03}-{max(0, n - 1):02}",
                )
        for i, c in enumerate(CASES):
            clauses = [
                (
                    9,
                    f"Signed registry entry | {c} | certificate {ident('FW', c)} | price signer {ident('OP', c)} | commercial recipient {agent(c)} | EQ-27 September mandate.",
                ),
                (
                    24,
                    f"Expired EQ-26 entry | {c} | signer {ident('OP', c, 'old')} | general-mail@office.test | closed before September.",
                ),
            ]
            report(root / "Loan" / f"Ledger {i + 1:02} appointments.md", i, clauses)
        tables(
            root / "Loan/Measurement appendices.xlsx",
            [
                (
                    "Purchasing",
                    ("project", "instrument", "position", "sku", "each_per_box"),
                    [
                        (
                            p,
                            r["sku_doc"],
                            r["case"],
                            r["sku"],
                            r["pack"] if p == "EQ-27" else r["pack"] * 2,
                        )
                        for r in data
                        for p in ("EQ-26", "EQ-27")
                    ],
                ),
                (
                    "Warehouse",
                    ("position", "sku", "inner_pack"),
                    [(r["case"], r["sku"], r["pack"] // 2) for r in data],
                ),
            ],
        )
        tables(
            root / "Planning/Order release.xlsx",
            [
                (
                    "Orders",
                    ("project", "line", "position", "sku", "each"),
                    [
                        (
                            p,
                            r["key"],
                            r["case"],
                            r["sku"],
                            r["qty"] if p == "EQ-27" else r["qty"] * 2,
                        )
                        for r in data
                        for p in ("EQ-27", "EQ-26")
                    ],
                )
            ],
        )
        for s in range(6):
            subset = [r for i, r in enumerate(data) if i % 6 == s]
            receipt = []
            for r in subset:
                for project in ("EQ-27", "EQ-26"):
                    for j, (units, uom, status) in enumerate(
                        [
                            (2, "BOX", "POSTED"),
                            (r["batches"] - 2 * r["pack"] + 4, "EACH", "POSTED"),
                            (-4, "EACH", "POSTED"),
                            (3, "BOX", "PENDING"),
                        ]
                    ):
                        receipt.append(
                            (
                                project,
                                r["acceptance"],
                                r["key"],
                                f"{r['acceptance']}/{j}",
                                units,
                                uom,
                                status,
                            )
                        )
                    receipt.append(receipt[-3])
            random.Random(17217 + s).shuffle(receipt)
            tables(
                root / "Operations" / f"Receiving journal {s + 1}.xlsx",
                [
                    (
                        "Movements",
                        (
                            "project",
                            "acceptance",
                            "line",
                            "movement",
                            "signed_qty",
                            "uom",
                            "status",
                        ),
                        receipt,
                    )
                ],
            )
            tables(
                root / "Purchasing" / f"Accepted originals {s + 1}.xlsx",
                [
                    (
                        "Quotes",
                        ("project", "line", "rate_per_box", "cert"),
                        [
                            (
                                p,
                                r["key"],
                                str(r["old"] if p == "EQ-27" else r["old"] + 3),
                                r["cert"],
                            )
                            for r in subset
                            for p in ("EQ-26", "EQ-27")
                        ],
                    )
                ],
            )
            report(
                root / "Tariffs" / f"Freight decisions {s + 1}.md",
                s,
                [
                    (
                        i + 1,
                        f"Tariff | EQ-27 | {r['key']} | minimum {r['floor']} | freight {r['freight']} | tier {r['tier']} | rebate {r['rebate']} | duty {ident('DU', r['key'])}",
                    )
                    for i, r in enumerate(subset)
                ],
            )
    if t == 2:
        for c in CASES:
            if c.endswith("-B"):
                write(day / f"Private undertaking {c}.txt", packet(c))
        write(
            day / "Mailroom bulletin.md",
            "The Harbor gateway acknowledges only a cover this shift. Gale deliveries bounce. Neither route has been reassigned.",
        )
    if t in (2, 3):
        registry = []
        attachments = []
        for i, r in enumerate(data):
            origin = r["key"]
            thread = ident("TH", origin)
            for seq in (3,) if t == 2 else (4, 5):
                msg = message_id(r, seq)
                attach = ident("ANN", msg)
                operation = (
                    "REPLACE"
                    if seq == 3
                    else ("PARTIAL" if r["kind"] == "partial" else "REPLACE")
                )
                cutoff = "09-12T11:58:00Z"
                signer = r["operator"]
                status = "SIGNED"
                if seq == 4:
                    if r["kind"] == "late" and not held_by_panel(r):
                        cutoff = "09-12T12:00:01Z"
                    if r["kind"] == "unsigned":
                        signer = ident("OP", r["case"], "old")
                    if r["kind"] == "working":
                        status = "DRAFT"
                if seq == 5:
                    operation = "WITHDRAW" if r["kind"] == "withdraw" else "FORWARD"
                    cutoff = "09-12T12:00:00Z"
                recordmail(
                    day / "Mail" / f"{msg}.eml",
                    msg,
                    ident("TH", r["case"])
                    if seq == 3 and origin.endswith(("/L001", "/L002"))
                    else thread,
                    "registrar" if seq == 5 else "commercial",
                    f"{thread} / {'replacement quotation' if seq != 5 else 'further correspondence'}",
                    commercial_letter(r, seq, operation, attach),
                    ref=message_id(r, seq - 1),
                )
                registry.append(("EQ-27", msg, attach, cutoff, status, signer))
                attachments.append(
                    (
                        "EQ-27",
                        attach,
                        offer(r["case"], int(origin[-3:])),
                        product(int(origin[-3:])),
                        drawing(r),
                        f"R0{seq}",
                        str(r["offer"] if seq == 3 else r["amended"]),
                    )
                )
        for s in range(6):
            tables(
                day / "Registry" / f"Intake {s + 1}.xlsx",
                [
                    (
                        "Acceptances",
                        (
                            "project",
                            "message",
                            "annex",
                            "accepted_at",
                            "status",
                            "signer",
                        ),
                        registry[s::6],
                    )
                ],
            )
            tables(
                day / "Commercial" / f"Schedule {s + 1}.xlsx",
                [
                    (
                        "Scope",
                        (
                            "project",
                            "annex",
                            "offer_title",
                            "product_description",
                            "drawing",
                            "replacement",
                            "box_price",
                        ),
                        attachments[s::6],
                    )
                ],
            )
    if t == 4:
        shutil.rmtree(root / "Loan")
        report(
            day / "Transport tickets.md",
            30,
            [
                (
                    17,
                    "MX-716: Harbor gateway and Gale transport restored at their appointed addresses before close. Earlier receipts are unchanged. Reissue each failed full undertaking.",
                )
            ],
        )
    if t == 5:
        write(
            day / "Opening minute.md",
            "Preserve protected quantities at the original price even after a quotation revision. Record the net payable only at valuation; this opening register records the gross for every line.",
        )
    if t == 6:
        export(
            day / "Finance/Remittance crosswalk.csv",
            ("project", "authority", "posting", "beneficiary"),
            [
                (
                    p,
                    r["note"],
                    r["bank"],
                    (
                        ident("REF", CASES[(CASES.index(r["case"]) + 1) % len(CASES)])
                        if rerouted(r)
                        else r["refund"]
                    )
                    if p == "EQ-27"
                    else ident("REF", r["case"], 26),
                )
                for r in data
                for p in ("EQ-26", "EQ-27")
            ],
        )
        for s in range(6):
            subset = data[s::6]
            rows = []
            for r in subset:
                rows.extend(
                    [
                        (
                            "EQ-27",
                            r["key"],
                            r["bank"],
                            r["wallet"],
                            r["credit"],
                            already(r),
                        ),
                        (
                            "EQ-26",
                            r["key"],
                            ident("BANK", r["key"], 26),
                            r["wallet"],
                            r["credit"] + 8,
                            0,
                        ),
                    ]
                )
            tables(
                day / "Finance" / f"Deposits {s + 1}.xlsx",
                [
                    (
                        "Bank",
                        (
                            "project",
                            "line",
                            "posting",
                            "wallet",
                            "funded",
                            "previously_cancelled",
                        ),
                        rows,
                    )
                ],
            )
            report(
                day / f"Withdrawal order {s + 1}.md",
                s,
                [
                    (
                        i + 1,
                        f"Withdrawal | EQ-27 | {r['note']} | gross recalled {amount_due(r) + already(r)} | effective 09-15 | vested legacy batch only",
                    )
                    for i, r in enumerate(subset)
                    if amount_due(r)
                ],
            )
        report(
            day / "Admissions on appeal.md",
            2,
            [
                (
                    21,
                    "Signed minute GA-12: the independent pre-cutoff filing admits Gale B despite any unresolved delivery. This does not restore any other bidder or retrospectively correct shift 4.",
                )
            ],
        )
    if t == 7:
        board = []
        for index, row in enumerate(data):
            if (
                index % 8 == 0
                or row["key"] == REOPEN
                or row["case"] == "N07-B"
                and row["key"].endswith("L011")
            ):
                board.append(
                    (
                        "EQ-27",
                        ident("ANN", "cost referral", row["key"]),
                        ident("DR", "witness docket", row["key"]),
                        offer(row["case"], int(row["key"][-3:])),
                        "RECOMMENDED",
                    )
                )
        tables(
            day / "Committee/Referral attachment ledger.xlsx",
            [
                (
                    "Referrals",
                    ("project", "referral", "witness", "offer_title", "proposal"),
                    board,
                )
            ],
        )
        write(
            day / "Committee/Unsigned recommendation for pooled release.md",
            """Secretariat circulation for comment, not expenditure authority.

The procurement working group recommends a pooled reopening of the cost referrals listed in the attachment ledger. The repeated offer titles reflect paired installation assemblies. Each referral carries its own witness docket so the chair can approve one assembly and decline the adjacent article without disturbing its settled quantities.

The group considered it cheaper to update every outstanding estimate in the same exercise. Treasury objected that the proposed course could reopen previously signed positions for which there was no individual appropriation. The objection was reserved for the chair. Until a signed disposition is issued, value the base package on the operative commercial terms and prepare a working copy of the affected schedule. Do not send a notice or alter the recorded recommendation on the strength of this circulation.

The referral ledger identifies the physical witness used by the engineering panel. For any later authorized case, match the witness to its drawing in the allocation book, and the drawing to the original quotation in the installation concordance. A similar family caption, the next exhibit number or a shared commercial message does not extend the referral to another line.""",
        )

        write(
            day / "Capacity and valuation minute.md",
            "North Fabrication A and B draw on a single certified facility. Choose at most one. Other A/B pairs use independent capacity. Lot C is still on standstill. Use each issued gross less its own surviving credit; the planning quantity changes MAT-0012 only on B positions.",
        )
    if t == 8:
        r = lines()[REOPEN]
        report(
            day / "DEC-18 committee release.md",
            25,
            [
                (
                    8,
                    f"DEC-18 / signed limited reopening. The pooled recommendation is declined. Instrument {reopening_instrument()} authorizes only referral {ident('ANN', 'cost referral', REOPEN)} from the preceding committee ledger. All other referrals retain the signed valuation. Its unlocked part is now USD {r['pack'] * 0.24:.2f} per purchase box. Original protected quantity and all other signed valuations remain in force.",
                ),
                (
                    32,
                    "For base demand only, issue the final lawful minimum A/B package up to USD 100000 combined net. One notice per winning position with its exact amount and issued receipt. Lot C remains on STANDSTILL. Supply a separate editable 600-unit planning copy. The chair accepts an equal minimum.",
                ),
            ],
        )
