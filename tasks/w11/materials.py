"""Build dated public exhibit trees. All manifests and signal tags stay outside the office."""

import argparse
import csv
from hashlib import sha256
from itertools import islice
from pathlib import Path
from random import Random
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import json

from openpyxl import Workbook

from .archive import HEADERS, genre_for, history, passages
from .dossier import plan, sizes_by_exhibit
from .graph import ACCOUNTS, CODES, COMPANIES, PRODUCTS, PROTECTED, origin
from .world import TICKETS, token_for, ref, shared_dealer
from .workbook import template


def signal_classes(exhibits):
    labels = {e.label: "decision" for e in exhibits if e.driving}
    adjacent = [e for e in exhibits if not e.driving]
    Random(25709).shuffle(adjacent)
    for i, e in enumerate(adjacent):
        labels[e.label] = "adjacent" if i < 156 else "stable"
    return labels


def statute(e):
    mandate = {
        "01": "At a transfer of a collection account, give effect to the bank's value date. Preserve the received amount and the originating envelope. Reclassification carries the original gross between the two named accounts. A wrong beneficiary or an uncollected sweep leaves the full balance unapplied. A disputed obligor permits a fifteen percent deposit less USD 75. A disputed assembly permits ten percent less USD 38 per unit for return freight. Late recovery releases ninety-four percent of the incremental recovered balance.",
        "02": "A warranty follows the service undertaking attached to the installed assembly. A trade name can describe multiple physical assemblies. The counterfoil, inspected component or dealer accreditation establishes what the customer received.",
        "03": "Customs arrears remain with the entity liable in the historical assessment period. Ownership of the bank account and physical performance of the supply contract are independent of that period. A wrong taxpayer cannot use the clearance. A misclassified assembly retains eighteen percent of the supported value less the assessment difference, its twelve percent surcharge and the USD 120 filing charge.",
        "04": "Product ownership passes when the buyer accepts the installed assembly. A later change in the ordering system cannot novate a particular accepted supply contract.",
        "05": "Indemnity attaches to the period assessed. Separate the operating fulfiller, the registered collector of cash and the taxpayer on inherited arrears. Record all three in a joint allocation.",
        "06": "Record an open acquisition difference even if the operating business changes hands. Preserve both the original booking and the correcting entry when the external partner presents the source.",
        "07": "A component report distinguishes the actual assembly. Substitute packing can carry the same ordering mark. Dealer references and receiving slips follow the lot and survive a change of catalogue.",
        "08": "The warranty reserve uses the gross approved remedy. Check the installed assembly, term in months, applicable undertaking and accountable taxpayer before registering the service undertaking.",
        "09": "A counterparty outside the transfer schedule keeps its contract and bank mandate. An unchanged account still requires positive confirmation in the closing control register.",
        "10": "Read an annex within its scope of territory, signing date and substance. A minute adopted by the war room may settle operating priority when the written sources concern different grants.",
        "11": "Retain the issued receipt even after a return. Recovery of a cash item in a later window cannot change the earlier payment record. Refer to both instruments in the closing audit.",
    }
    return mandate.get(e.label[-2:], "") if e.label.startswith("DEED-") else ""


def prose(e, count, signal):
    if e.suffix == "eml" and not e.text.startswith("From:"):
        header = f"From: {genre_for(e)}.desk@nexus.example\nTo: records@meridian.example\nSubject: {e.label} {e.subject}\n"
    else:
        header = "" if e.text.startswith("From:") else f"{e.label} | {e.subject}\n"
    sections = [header + e.text]
    if e.suffix == "txt":
        sections.append(statute(e))
    records = history(e, signal)
    genre = genre_for(e)
    remaining = count - sum(len(s.split()) for s in sections)
    if remaining < 0:
        raise ValueError(f"Exhibit {e.label} exceeds allocated size")
    # Keep attached advices whole. Tail fields identify the same consignment and
    # are selected in complete business units, so no sentence is cut at a quota.
    r = next(records)
    while remaining >= 35:
        variants = passages(r, genre)
        valid = [v for v in variants if len(v.split()) <= remaining]
        if not valid:
            break
        text = " ".join(valid)
        if len(text.split()) > remaining:
            text = valid[0]
        sections.append(text)
        remaining -= len(text.split())
        r = next(records)
    tail = (
        f"Receiving advice {r.batch} signed by {r.technician}.",
        f"Delivery station {r.station}.",
        f"Inspected {r.examined} pieces.",
        f"Invoice {r.invoice}.",
        f"Gross USD {r.gross}.",
        f"Destination {r.destination}.",
        f"Carrier {r.carrier}.",
        f"Value date {r.day}.",
        f"Remitter {r.buyer}.",
        f"Originator {r.principal}.",
        f"Manifest {r.batch}.",
    )
    for phrase in tail:
        n = len(phrase.split())
        if remaining >= n:
            sections.append(phrase)
            remaining -= n
    if remaining:
        fields = (r.invoice, r.day, r.mark, r.batch, r.account, r.destination)
        sections.append(" ".join(fields[:remaining]))
    result = "\n\n".join(s for s in sections if s) + "\n"
    if len(result.split()) != count:
        raise ValueError((e.label, count, len(result.split())))
    return result


def master_rows(label):
    if label == "Master-Products":
        return [
            (
                "Order mark",
                "Contracting group",
                "Catalogue USD",
                "Levy percent",
                "Term months",
                "Assembly",
                "Original collection",
            )
        ] + [
            (
                f"SKU-{p.code}",
                origin(p.code),
                p.price,
                p.tax_pct,
                p.warranty,
                p.part,
                ACCOUNTS[
                    CODES.index(p.code) % 4
                    if CODES.index(p.code) < 12
                    else 4 + (CODES.index(p.code) - 12) % 8
                ],
            )
            for p in PRODUCTS
            if not p.born
        ]
    if label == "Master-Entities":
        return [
            ("Registered company", "Ledger classification", "Retained original")
        ] + [
            (c, "Operating subsidiary", f"{c} certificate of existence")
            for c in COMPANIES
        ]
    if label == "Master-Bank":
        return [("Account", "Registered owner", "Currency")] + [
            (a, COMPANIES[i if i < 4 else 6 + i - 4], "USD")
            for i, a in enumerate(ACCOUNTS)
        ]
    if label == "Master-Dealers":
        return [
            (
                "Order mark",
                "Component",
                "Dealer imprint",
                "Receiving slip",
                "Lot",
                "Framework",
                "Remitter",
                "Branch accreditation",
            )
        ] + [
            (
                f"SKU-{p.code}",
                p.part,
                *(
                    token_for(p, f)
                    for f in (
                        "channel",
                        "batch_book",
                        "batch_serial",
                        "frame_sign_date",
                        "wire_origin",
                    )
                ),
                shared_dealer(p.code),
            )
            for p in PRODUCTS
            if not p.born
        ]
    return []


def supporting_rows(e):
    if e.label.startswith("WIRE-"):
        for t in TICKETS:
            if t.window != 3:
                continue
            serial = int(t.key[3:], 16)
            advice, wire, slip = (ref(p, serial) for p in ("ADV", "SWF", "TLY"))
            if e.label == "WIRE-A":
                item, pointer = advice, wire
            elif e.label == "WIRE-B":
                item, pointer = wire, slip
            else:
                item, pointer = slip, t.order.invoice
            yield (
                t.order.delivery,
                item,
                t.customer,
                origin(t.order.code),
                f"SKU-{t.order.code}",
                t.units,
                "",
                "",
                "",
                t.amount,
                "7721" if t.order.invoice.startswith("INV-A-") else "clearing",
                pointer,
            )
    if e.label.startswith("MANDATE-"):
        for company in PROTECTED:
            code = CODES[12 + COMPANIES.index(company) - 6]
            account = ACCOUNTS[4 + (CODES.index(code) - 12) % 8]
            yield (
                "2025-03-24",
                "Confirmed",
                company,
                company,
                f"SKU-{code}",
                "",
                "",
                "",
                "",
                "",
                account,
                "standing mandate",
            )
    if e.label in ("POST-A", "POST-B", "HIST-A", "HIST-B"):
        openings = [t for t in TICKETS if t.group == "opening"]
        t = openings[int(e.label.endswith("B"))]
        yield (
            t.order.delivery,
            t.key,
            t.customer,
            origin(t.order.code),
            f"SKU-{t.order.code}",
            t.units,
            "",
            "",
            "",
            t.amount,
            "suspense",
            "Acquisition difference",
        )


def table_rows(e, n, signal):
    rows = [(*r, "Bank operations", "Desk control") for r in supporting_rows(e)]
    rows.extend(r.commercial_row() for r in islice(history(e, signal), n - len(rows)))
    if e.label.startswith("WIRE-"):
        Random(e.label).shuffle(rows)
    return rows


def archive_book(book, path):
    """Remove wall-clock and ZIP metadata from deterministic public office files."""
    from datetime import datetime

    stamp = datetime(2025, 1, 1, 0, 0)
    book.properties.created = book.properties.modified = stamp
    from io import BytesIO
    import re

    raw = BytesIO()
    book.save(raw)
    with ZipFile(raw) as original, ZipFile(path, "w", ZIP_DEFLATED) as target:
        for name in sorted(original.namelist()):
            data = original.read(name)
            if name == "docProps/core.xml":
                data = re.sub(
                    rb"(<dcterms:modified[^>]*>)[^<]+",
                    rb"\g<1>2025-01-01T00:00:00Z",
                    data,
                )
            member = ZipInfo(name, (2025, 1, 1, 0, 0, 0))
            member.compress_type = ZIP_DEFLATED
            target.writestr(member, data)


def write_table(e, n, signal, path):
    if e.suffix == "csv":
        with path.open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(HEADERS)
            writer.writerows(table_rows(e, n, signal))
        return
    book = template() if e.label == "cutover_router" else Workbook()
    ms = master_rows(e.label)
    first = book.active
    if e.label != "cutover_router":
        first.title = "Authority" if ms else "Incoming"
        for row in ms or [HEADERS]:
            first.append(row)
    tabs = [
        book.create_sheet(name)
        for name in ("Cash control", "Shipment book", "Acceptance register")
    ]
    supplements = (
        (
            "Statement line",
            "Advice day",
            "Payer instruction",
            "Discount USD",
            "Gross USD",
            "Clearing reference",
        ),
        (
            "Package label",
            "Waybill",
            "Port of discharge",
            "Receiving station",
            "Carrier",
            "Count inspected",
            "Rejected",
        ),
        (
            "Certificate",
            "Examining officer",
            "Assembly observed",
            "Quantity retained",
            "Accepted pieces",
            "Release station",
        ),
    )
    for ws, fields in zip(tabs, supplements):
        ws.append((*HEADERS, *fields))
    primary_rows = first.max_row - 1
    for i, r in enumerate(islice(history(e, signal), n - primary_rows)):
        if i % 3 == 0:
            extra = (r.invoice, r.day, r.buyer, r.allowance, r.gross, r.batch)
        elif i % 3 == 1:
            extra = (
                r.mark,
                r.batch,
                r.destination,
                r.station,
                r.carrier,
                r.examined,
                r.rejected,
            )
        else:
            extra = (
                r.batch,
                r.technician,
                r.component,
                r.rejected,
                r.units - r.rejected,
                r.station,
            )
        tabs[i % 3].append((*r.commercial_row(), *extra))
    archive_book(book, path)


def build(root):
    exhibits = plan()
    sizes = sizes_by_exhibit(exhibits)
    signals = signal_classes(exhibits)
    manifest = []
    for e in exhibits:
        folder = root / f"R{e.window:02}"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{e.label}.{e.suffix}"
        if e.suffix in ("xlsx", "csv"):
            write_table(e, sizes[e.label], signals[e.label], path)
        else:
            path.write_text(prose(e, sizes[e.label], signals[e.label]))
        manifest.append(
            dict(
                path=str(path.relative_to(root)),
                signal=signals[e.label],
                sha256=sha256(path.read_bytes()).hexdigest(),
            )
        )
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    args.manifest.write_text(json.dumps(build(args.root), indent=2) + "\n")
