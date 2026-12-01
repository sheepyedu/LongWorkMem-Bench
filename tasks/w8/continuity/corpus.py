"""Build the dated office from domestic custody records and attributed comparative exhibits."""

import csv, gzip, io, json, re
from pathlib import Path
from collections import Counter, defaultdict
from xml.etree import ElementTree
from openpyxl import Workbook
from ..materials import stable_xlsx
from ..release_pack import install
from ..validation import digest_file
from ..sources.build import EXCLUDE, sections
from .business import *
from .papers import evidence, minutes


def references(cache):
    items = []
    for p in sorted((cache / "raw").glob("*.json")):
        r = json.loads(p.read_text())
        raw = sections(r.get("text", ""))
        if len(raw.split()) < 80 or EXCLUDE.search(raw):
            continue
        items.append(
            (f"CBP CROSS {p.stem}, {r.get('title', 'Comparative ruling')}", raw)
        )
    for p in sorted(cache.glob("cfr-*.xml")):
        vol = p.stem.split("-")[-1]
        for sec in ElementTree.parse(p).findall(".//SECTION"):
            title = " ".join(
                t.strip()
                for k in ("SECTNO", "SUBJECT")
                for elem in sec.findall(k)
                for t in elem.itertext()
            )
            raw = " ".join(
                " ".join(elem.itertext())
                for elem in sec
                if elem.tag in ("P", "FP", "EXTRACT", "EXAMPLE", "NOTE", "GPH", "CITA")
            )
            if len(raw.split()) < 30 or EXCLUDE.search(raw + title):
                continue
            items.append((f"19 CFR (2024), volume {vol}, {title}", raw))
    return items


def correspondence(sh, j, kind):
    lots = [x for x in LOTS if x.shift <= sh]
    x = lots[(j * 13 + sh) % len(lots)]
    d = DEEDS[x.case]
    subjects = (
        "monthly warehouse allocation",
        "capital committee minutes",
        "claims correspondence",
        "disputed inspection receipt",
        "broker transition report",
        "customer pricing circular",
        "plant utilization review",
        "sale qualification memorandum",
        "credit committee record",
        "unreconciled shipping schedule",
        "return merchandise review",
        "maintenance cost distribution",
    )
    label = subjects[(j + sh) % len(subjects)]
    body = [
        f"Our file on {x.work} includes two cost proposals. The claimant presented a renewal before the trustee confirmed who held the equipment. Treasury recorded the unresolved amount as a planning provision. The draft can support a budget estimate but authorizes no payment.",
        f"The counterparty traced an older receipt to {d.plant}. The invoice agent handled several estates through that address. The panel asked for a serial-level custody record, a dated acceptance, and the mandate effective when the port actually received the shipment.",
        f"Dispatch logged {x.traveler} in a consolidated consignment. A different party owns the replacement bay and the two units passed through the same booking desk. Accounts payable kept the carrier invoice intact and sent the title question back to the trustee.",
        f"An operations forecast for {d.name} measured output at machine completion, before the quality group removed scrap and rework. The projection is suitable for staffing. It cannot establish accepted deliveries to a customer. A later signed stock correction must be dated when received.",
        f"The client asked about {x.entity} during a meeting about warranty recovery. The product warranty turns on acceptance by the buyer while the bank draws against an entirely separate instrument. The credit manager retained both claims under separate account numbers.",
        f"At the close of the prior review {d.name} reserved a contingent recovery. The booking was internal. A bank credit must be matched to the correct estate, liquidation date and paid entry before the cash officer can release the residual demand.",
    ][(j * 7 + sh) % 6]
    return f"{d.name} {label} {j + 1}", body


def business_books(deck, register):
    for sh in range(1, 15):
        books = []
        for name, cols in (
            (
                "Factory dispatch",
                ("production", "revision", "status", "destination", "gross_units"),
            ),
            ("Acceptance lab", ("inspection", "revision", "net_passed", "purpose")),
            ("Settlement routing", ("production", "inspection", "meter", "period")),
        ):
            wb = Workbook()
            ws = wb.active
            ws.title = name
            ws.append(cols)
            books.append(wb)
        per = sh - 1
        if per <= 12:
            for ci, d in enumerate(DEEDS):
                seen = set()
                for r in meter_period(ci, per):
                    books[0].active.append(
                        [r.production, r.revision, r.status, r.destination, r.quantity]
                    )
                    books[1].active.append(
                        [r.inspection, r.revision, r.passed, r.purpose]
                    )
                    if r.production not in seen:
                        books[2].active.append(
                            [r.production, r.inspection, d.pool, per]
                        )
                        seen.add(r.production)
        ws = books[1].create_sheet("Signed amendments")
        ws.append(("inspection", "subtract_passed", "effective_attendance"))
        prev = sh - 3
        if prev in (2, 4, 6, 8):
            for ci in range(6):
                ids = list(dict.fromkeys(r.inspection for r in meter_period(ci, prev)))
                for k, ident in enumerate(ids):
                    if restatement(ci, prev, k):
                        ws.append((ident, 12, sh))
        for k, wb in enumerate(books):
            ws = wb.create_sheet("Warehouse movements")
            ws.append(("receipt", "date", "shipment", "movement", "units", "bay"))
            for j in range(46):
                x = [x for x in LOTS if x.shift <= sh][
                    (sh + k * 7 + j) % sum(x.shift <= sh for x in LOTS)
                ]
                ws.append(
                    (
                        tag("DM", f"{sh}/{k}/{j}"),
                        DAYS[sh - 1],
                        x.traveler,
                        ("repack", "inspection return", "storage move")[j % 3],
                        15 + j,
                        3 + j % 21,
                    )
                )
            register(
                sh,
                "book",
                f"JN-{sh:02}{k} - {wb.worksheets[0].title}.xlsx",
                stable_xlsx(wb),
                None,
            )
        if sh in (1, 7, 14):
            wb = Workbook()
            ws = wb.active
            ws.title = "Insurance lines"
            ws.append(
                ("endorsement", "broker", "lot", "coverage", "basis", "insured_value")
            )
            for j in range(640):
                x = LOTS[j % sum(x.shift <= sh for x in LOTS)]
                ws.append(
                    (
                        tag("INS", f"{sh}/{j}"),
                        x.channel,
                        x.traveler,
                        ("fire", "water", "return", "transit")[j % 4],
                        ("invoice", "replacement")[j % 2],
                        x.face + 220 * j,
                    )
                )
            register(
                sh,
                "book",
                f"IN-{sh:02} - Insured interest portfolio.xlsx",
                stable_xlsx(wb),
                None,
            )


def tables(register):
    for sh in range(1, 15):
        for k in range(6 if sh <= 8 else 5):
            suffix = (
                "Migrated liquidations",
                "Reserve transfers",
                "Loading instructions",
                "Broker invoices",
                "Remittance sorting",
                "Inspection queue",
            )[k]
            buf = io.StringIO()
            w = csv.writer(buf)
            if sh == 1 and k == 0:
                w.writerow(
                    (
                        "legacy_entry",
                        "channel",
                        "accepted_head",
                        "entry_day",
                        "liquidated_day",
                        "basis_usd",
                        "paid_usd",
                    )
                )
                for x in OPENINGS:
                    d = DEEDS[x.case]
                    w.writerow(
                        (
                            x.entity,
                            tag("CH", d.name),
                            getattr(d, x.role),
                            x.day,
                            x.liquidation,
                            x.basis,
                            x.paid,
                        )
                    )
            else:
                w.writerow(
                    (
                        "record",
                        "traveler",
                        "counterparty",
                        "business_day",
                        "class",
                        "amount",
                        "status",
                    )
                )
                lots = [x for x in LOTS if x.shift <= sh]
                for j in range(110):
                    x = lots[(j * 7 + k) % len(lots)]
                    w.writerow(
                        (
                            tag("RR", f"{sh}/{k}/{j}"),
                            x.traveler,
                            x.channel,
                            DAYS[sh - 1],
                            suffix,
                            170 + j * (k + 2),
                            ("estimated", "booked other account", "cancelled")[j % 3],
                        )
                    )
            register(
                sh,
                "csv",
                f"RG-{sh:02}{k} - {suffix}.csv",
                buf.getvalue().encode(),
                None,
            )


def build(deck, cache):
    manifest = install(deck)

    def register(sh, kind, name, raw, words):
        path = deck / f"{sh:02}" / name.replace("/", "-")
        path.write_bytes(raw)
        manifest.append(
            dict(
                path=str(path.relative_to(deck)),
                kind=kind,
                code=name.split(" - ")[0],
                shift=sh,
                sha256=digest_file(path),
                words=words,
            )
        )

    docs = evidence()
    for kind, target in (("legal", 124), ("mail", 314), ("engineering", 119)):
        missing = target - sum(len(v) for (s, k), v in docs.items() if k == kind)
        for j in range(missing):
            sh = j % 14 + 1
            docs[sh, kind].append(correspondence(sh, j, kind))
    items = references(cache)
    # Each passage goes into one dossier, with its original source and sequence retained.
    # Section front matter survives splits across a long administrative record.
    groups = defaultdict(list)
    for label, raw in items:
        words = raw.split()
        for i in range(0, len(words), 390):
            block = " ".join(words[i : i + 390])
            if len(block.split()) < 16:
                continue
            key = (
                "legal"
                if re.search(
                    r"protest|adjudicat|judg|ruling|appeal|liquidat|duties", label, re.I
                )
                else "engineering"
                if re.search(
                    r"manufactur|quantit|equipment|assembl|machine|processing|classification",
                    label,
                    re.I,
                )
                else "mail"
            )
            groups[key].append(
                f"Comparative exhibit | {label} | excerpt {i // 390 + 1}\n{block}"
            )
    for v in groups.values():
        v.reverse()
    for (sh, kind), records in sorted(docs.items()):
        for j, (title, operative) in enumerate(records):
            code = tag(
                {"legal": "IN", "mail": "CX", "engineering": "FA"}[kind],
                f"{sh}/{title}/{j}",
            )
            intro = {
                "legal": "Register of domestic instruments and proceedings",
                "engineering": "Engineering records room | Custody and inspection",
                "mail": "From: Correspondence registry <desk@meridian.example>\nTo: Treasury case desk <imports@meridian.example>",
            }[kind]
            parts = []
            target = {"legal": 2430, "mail": 1240, "engineering": 1950}[kind] + number(
                code
            ) % 350
            count = len(operative.split())
            while count < target:
                bucket = groups[kind] or max(groups.values(), key=len)
                if not bucket:
                    raise ValueError("Insufficient unique comparative text")
                item = bucket.pop()
                parts.append(item)
                count += len(item.split())
            idx = number(code) % max(1, len(parts))
            parts.insert(idx, f"{title} | Day {DAYS[sh - 1]}\n{operative}")
            # Charter is the office's operational entry point.
            if operative.startswith("Treasurer's operating circular"):
                parts.insert(0, parts.pop(idx))
            text = (
                f"{intro}\nSubject: {title}\nFile: {code}\nForeign exhibits are archived comparisons; domestic orders and certified accounts govern.\n\n"
                + "\n\n".join(parts)
                + "\n"
            )
            ext = "eml" if kind == "mail" else "md"
            register(
                sh, kind, f"{code} - {title}.{ext}", text.encode(), len(text.split())
            )
    business_books(deck, register)
    tables(register)
    for sh in range(1, 15):
        path = deck / "streams" / f"{16 + sh:02}.txt"
        path.write_text(
            f"Minutes of the supplementary treasury committee. Attendance {sh}.\n"
            + minutes(sh)
            + "\n"
        )
    (deck / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
