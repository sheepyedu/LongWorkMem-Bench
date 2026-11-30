"""Publish the rolling enterprise archive. Each packet aggregates distinct work orders."""

import csv
import gzip
import hashlib
import json
from datetime import date, timedelta
from pathlib import Path
from random import Random

from openpyxl import Workbook, load_workbook

from tasks.w6.workbooks import stable_save

from .business import CLIENTS
from .correspondence import narrative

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


def primary_rows(paths):
    counts = {"csv": 0, "xlsx": 0}
    for path in paths:
        if path.suffix == ".csv":
            with path.open(newline="") as f:
                counts["csv"] += max(0, sum(1 for _ in csv.reader(f)) - 1)
        elif path.suffix == ".xlsx":
            wb = load_workbook(path, read_only=True)
            counts["xlsx"] += sum(max(0, ws.max_row - 1) for ws in wb)
            wb.close()
    return counts


def publish(work, day, existing, measured):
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
        if kind in ROWS:
            # Reassign primary document rows to the month's register allowance.
            original_start = first - existing.get(kind, 0)
            carry = sum(ROWS[kind][original_start:first]) - measured[kind]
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
                extra = carry // (count - offset) if offset < count - 1 else carry
                if ROWS[kind][i] == max(ROWS[kind]):
                    extra = 0
                # Keep the largest official register at the declared cap.
                if i + 1 < len(ROWS[kind]) and ROWS[kind][i + 1] == max(ROWS[kind]):
                    extra = carry
                carry -= extra
                packet(path, i, kind, ROWS[kind][i] + extra)
                continue
            if kind == "txt":
                raise RuntimeError("Missing regulatory source")
            title = f"{branch} | {dept} | {rng.choice(REASONS)}"
            body = [
                title
                if kind == "md"
                else f"From: {dept.lower()}@meridian.example\nSubject: {title}\n"
            ]
            # The cited transaction is in the opening register, irrespective
            # of which later desk owns the history packet.
            register = rng.randrange(1, 355)
            record = row(2_000_000 + register * 30_000 + rng.randrange(300))
            body.extend(narrative(record, dept, branch, rng, kind == "eml"))
            path.write_text("\n\n".join(body) + "\n")
