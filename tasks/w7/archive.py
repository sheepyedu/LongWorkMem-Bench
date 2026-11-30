"""Publish the rolling enterprise archive. Each packet aggregates distinct work orders."""

import csv
import gzip
import hashlib
import json
from datetime import date, timedelta
from pathlib import Path
from random import Random

from openpyxl import Workbook

from tasks.w6.workbooks import stable_save

from .business import CLIENTS, NAMES

TOTAL = {"md": 1680, "eml": 4920, "xlsx": 820, "csv": 780, "txt": 40}
OPENING = {"md": 770, "eml": 2330, "xlsx": 360, "csv": 350, "txt": 40}
DOMAINS = (
    "Contracts",
    "Quality",
    "Buying",
    "Planning",
    "Treasury",
    "Accounts",
    "Logistics",
)
BRANCHES = (
    "Plant B",
    "Consumer packaging",
    "Plant A",
    "Historical export desk",
    "Board proposals",
    "Closed tooling",
)
ARTICLES = (
    "carton insert",
    "invoice roll",
    "freight seal",
    "billing envelope",
    "assembly tray",
    "order card",
    "dispatch drum",
    "shipping case",
    "retention sleeve",
    "sample trolley",
    "reel holder",
    "meter tag",
)
REASONS = (
    "transfer of custody",
    "revised delivery date",
    "close of stocktake",
    "cash application",
    "early collection",
    "replacement carrier",
    "approved split shipment",
    "supplier credit",
    "temporary reservation",
    "buyer inspection",
    "warehouse relocation",
    "release of security",
)
PEOPLE = ("A. Reeve", "P. Kline", "O. Cho", "J. Boyd", "R. Ho", "M. Noor", "E. Mora")


def quota(kind, day):
    later = TOTAL[kind] - OPENING[kind]
    if day == 1:
        return OPENING[kind]
    return later * (day - 1) // 11 - later * (day - 2) // 11


def identifier(dept, num):
    return (
        hashlib.blake2s(f"{dept}:{num}:17217".encode(), digest_size=5)
        .hexdigest()
        .upper()
    )


def row(i):
    d = (date(2024, 10, 1) + timedelta(days=(i * 73) % 547)).isoformat()
    units = 1 + (i * 23) % 180
    gross = units * (17 + i % 73)
    return (
        identifier("ERP", i),
        identifier("buyer", i // 3),
        d,
        CLIENTS[i % 10],
        ARTICLES[i % 12],
        units,
        gross,
        (i * 13) % 9,
        identifier("carrier", i // 2),
    )


def sizes(count, total, median, maximum):
    """Preserve a long tail, exact total and the declared central packet size."""
    values = [median] * count
    values[-1] = maximum
    delta = total - sum(values)
    ids = (
        list(range(count // 2 + 1, count - 1))
        if delta >= 0
        else list(range(count // 2 - 1))
    )
    for k, index in enumerate(ids):
        share = delta // (len(ids) - k)
        values[index] += share
        delta -= share
    assert min(values) > 0 and sum(values) == total
    return values


ROWS = {"csv": sizes(780, 540000, 640, 28500), "xlsx": sizes(820, 985000, 1150, 16400)}
HEADER = (
    "work order",
    "purchase ref",
    "value date",
    "account",
    "article",
    "units",
    "invoice USD",
    "held units",
    "carrier reference",
)


def packet(path, idx, kind, n):
    start = 2_000_000 * int(kind == "xlsx") + idx * 30_000
    if kind == "csv":
        with path.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(HEADER)
            writer.writerows(row(start + i) for i in range(n))
        return
    wb = Workbook(write_only=True)
    sheets = 7 + (idx % 14 == 0)
    for k in range(sheets):
        ws = wb.create_sheet(f"Register {k + 1}")
        ws.append(HEADER)
        for i in range(n * k // sheets, n * (k + 1) // sheets):
            ws.append(row(start + i))
    stable_save(wb, path)


def entry(dept, rng, index):
    erp, po, dt, c, article, qty, gross, held, carrier = row(index)
    reason = rng.choice(REASONS)
    owner = rng.choice(PEOPLE)
    if dept == "Treasury":
        return (
            f"{dt} | {po}. {owner} reviewed the bank presentation for {gross:,} dollars "
            f"on the {article} account. The underlying dispatch was {erp}. The bank asked for "
            f"the collection reference {carrier} following {reason}. Of {qty} units invoiced, "
            f"{held} remained reserved when cash was applied to the buyer's statement."
        )
    if dept == "Quality":
        return (
            f"Disposition {erp} on {dt}. The custody card for {qty} units of {article} names "
            f"{carrier} as carrier and {po} as purchase authority. {owner} retained {held} "
            f"units pending {reason}. The document applies only to shipment {erp}; the disposition "
            f"was served on {NAMES[CLIENTS.index(c)]} under the historical operating agreement."
        )
    if dept == "Contracts":
        return (
            f"File {po}, reviewed {dt} by {owner}. The buyer, {NAMES[CLIENTS.index(c)]}, "
            f"requested {reason} for the {qty} units of {article} carried under {carrier}. "
            f"The signed schedule recorded {gross:,} dollars and a hold on {held} units. "
            f"The parties directed Accounts to attribute the variation to work order {erp}."
        )
    if dept == "Buying":
        return (
            f"Order {po} authorized {qty} units of {article} for {gross:,} dollars. "
            f"At the {dt} close, {owner} reconciled the carrier voucher {carrier} with the "
            f"plant ledger at {erp}. The receiving party retained {held} units following {reason}. "
            f"The next supplier statement must carry the same original buyer reference."
        )
    if dept == "Logistics":
        return (
            f"Dispatch {carrier} | The manifest dated {dt} carried {qty} units of {article} "
            f"against {erp}. The buyer's booking {po} covered a separate hold of {held} units. "
            f"{owner} endorsed the carrier copy following {reason}. Accounts recorded the complete "
            f"invoice at {gross:,} dollars in the ledger for {NAMES[CLIENTS.index(c)]}."
        )
    if dept == "Planning":
        return (
            f"At the {dt} planning meeting, {owner} released the booking for {qty} units "
            f"of {article}. The dispatch clerk identified {carrier} as the original carrier advice. "
            f"Under {po}, {held} units stayed on hold following {reason}. The booked sales value "
            f"of {gross:,} dollars follows the customer order, recorded locally as {erp}."
        )
    return (
        f"Customer statement {erp}, {dt}. {NAMES[CLIENTS.index(c)]} bought {qty} units "
        f"of {article} at an extended value of {gross:,} dollars. Matching the signed {po} "
        f"against dispatch {carrier}, {owner} found {held} units reserved following {reason}. "
        f"The receivable records the original invoice and the subsequent reservation separately."
    )


def publish(work, day, existing):
    """existing counts are the primary desk releases for this window."""
    if day == 1:
        docs = json.loads(
            gzip.decompress(
                Path(__file__)
                .with_name("sources")
                .joinpath("library.json.gz")
                .read_bytes()
            )
        )
        folder = work / "input/Regulatory library"
        folder.mkdir()
        for i, d in enumerate(docs):
            (folder / f"Extract {i + 1:02}.txt").write_text(
                d["title"] + "\n" + d["url"] + "\n\n" + d["body"]
            )
        existing["txt"] = existing.get("txt", 0) + len(docs)
    dest = work / "input" if day == 1 else work / "inbox" / f"{day:02}"
    recall_needed = (
        185 - sum(p.is_file() for p in (work / "input/loan").rglob("*"))
        if day == 1
        else 0
    )
    for kind in TOTAL:
        target = quota(kind, day)
        count = target - existing.get(kind, 0)
        if count < 0:
            raise ValueError(f"Primary releases exceed {kind} inventory at {day}")
        first = sum(quota(kind, d) for d in range(1, day)) + existing.get(kind, 0)
        for offset in range(count):
            i = first + offset
            dept = DOMAINS[i % 7]
            rng = Random(17217 + i + day * 9000 + len(kind) * 311)
            branch = BRANCHES[(i // 7) % len(BRANCHES)]
            folder = dest / "Operating archive" / dept / branch
            if kind == "md" and offset < recall_needed:
                folder = work / "input/loan/Counterpart histories"
            folder.mkdir(exist_ok=True, parents=True)
            path = folder / f"{identifier(dept + '-' + kind, i)}.{kind}"
            if kind in ROWS:
                packet(path, i, kind, ROWS[kind][i])
                continue
            if kind == "txt":
                raise RuntimeError("Missing regulatory source")
            title = f"{branch} | {dept} | {rng.choice(REASONS)}"
            body = [
                title
                if kind == "md"
                else f"From: {dept.lower()}@meridian.example\nSubject: {title}\n"
            ]
            # Each enclosure describes a distinct transaction in the monthly voucher book.
            count_entries = 29 if kind == "md" else 14
            for k in range(count_entries):
                body.append(
                    entry(dept, rng, (i * 257 + k * 53 + day * 919) % 1_000_000)
                )
            path.write_text("\n\n".join(body) + "\n")
