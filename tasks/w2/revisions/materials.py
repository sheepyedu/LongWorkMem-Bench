"""Release records from the purchasing, receiving, registry and treasury systems."""

import csv
import random
import shutil
from pathlib import Path
from ..materials import tables, write
from ..model import COMPANIES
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
        code = f"{i:03}-{j + 1:03}"
        subject = HEADS[(i + j) % 8]
        evidence = CONDITIONS[(i * 3 + j) % 8]
        qty = 18 + (i * 11 + j * 17) % 640
        text.append(
            f"## Item {code} / {site} works\n{subject} for delivery lot {i % 11 + 1} covers {qty} pieces in the "
            f"{('earlier', 'revised', 'provisional', 'closed')[j % 4]} dispatch under docket WH-{code}. "
            f"The recorded custodian is {list(COMPANIES.values())[(i + j) % 8]}. "
            f"The port engineer accepted the goods in {qty // 12} full inner packs with {qty % 12} pieces on the residual ticket. "
            f"Finance will match the original and {evidence} before carrying the amount of USD {qty * 13 + 17}.50 into terminal {i % 9 + 1}. "
            f"Outstanding corrections reference this file and item. Separate orders for the neighbouring berth retain their previous freight basis."
        )
    return text


def report(path, i, clauses):
    text = archive_note(i, 48)
    for number, clause in clauses:
        text.insert(1 + number, clause)
    write(path, "\n\n".join(text))


def recordmail(path, msg, thread, sender, subject, body, ref=None):
    write(
        path,
        f"From: {sender}@office.test\nTo: tender@office.test\nMessage-ID: <{msg}@office.test>\nReferences: <{ref or thread}@office.test>\nThread-Index: {thread}\nSubject: {subject}\n\n{body}",
    )


def export(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def release(work, t):
    day = work / "inbox" / f"shift-{t:02}"
    day.mkdir(exist_ok=True, parents=True)
    root = work / "input"
    data = list(lines().values())
    if t == 1:
        write(
            root / "Desk/Operating guide.md",
            Path(__file__).with_name("guide.md").read_text(),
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
                root / "Records" / SITES[i % 6] / f"Minute {i:03}.md",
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
                    / f"{thread:03}-{n:02}.eml",
                    f"H-{thread:03}-{n:02}",
                    f"H-{thread:03}",
                    "records",
                    subject,
                    "Procurement EQ-26 / inherited terminal correspondence.\n"
                    + "\n".join(archive_note(thread * 14 + n, 3)[1:]),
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
                    if r["kind"] == "late":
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
                    f"Instrument {attach}, scope list in the corresponding signed schedule. Project EQ-27.\n\n{operation} / sequence {seq}. The addressee should use the acceptance clock, not this message order. Commercially protected batches remain in force.\n\n"
                    + archive_note(i + seq, 2)[1],
                    ref=message_id(r, seq - 1),
                )
                registry.append(("EQ-27", msg, attach, cutoff, status, signer))
                attachments.append(
                    (
                        "EQ-27",
                        attach,
                        origin,
                        "commercial",
                        origin.replace("R02", f"R0{seq}"),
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
                            "original",
                            "family",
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
                    r["refund"] if p == "EQ-27" else ident("REF", r["case"], 26),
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
                    f"DEC-18 / signed limited reopening. Instrument RO-0018 corrects only {REOPEN}. Its unlocked part is now USD {r['pack'] * 0.24:.2f} per purchase box. Original protected quantity and all other signed valuations remain in force.",
                ),
                (
                    32,
                    "For base demand only, issue the final lawful minimum A/B package up to USD 100000 combined net. One notice per winning position with its exact amount and issued receipt. Lot C remains on STANDSTILL. Supply a separate editable 600-unit planning copy. The chair accepts an equal minimum.",
                ),
            ],
        )
