"""Business-side collection bank and outbound dispatch journal."""

from collections import Counter
from ..desk import money
from ..model import canonical_bidder
from .records import orders, REGISTERS, movements


def parse(reg, raw, events):
    if not isinstance(raw, dict) or None in raw:
        raise ValueError("Use named columns")
    row = {
        str(k).strip().lower(): str(v).strip() for k, v in raw.items() if v is not None
    }
    required = ("case", *REGISTERS[reg][1].split())
    if any(not row.get(k) or len(row[k]) > 160 for k in required):
        raise ValueError("Required columns: " + ", ".join(required))
    row = {k: row[k].upper() for k in required}
    jobs = {o["case"]: o for o in orders()}
    cells = {c["case"]: c for o in jobs.values() for c in o["cells"]}
    if row["case"] not in (
        cells if reg in ("sat_terms", "sat_open", "sat_return") else jobs
    ):
        raise ValueError("Unknown work order or segment")
    for col in ("rate", "units"):
        if col in row:
            value = money(row[col])
            a, b = value.split(".")
            if int(b):
                raise ValueError(col + " must be a whole number")
            row[col] = a
    if "state" in row and row["state"] not in ("ISSUE", "ESTIMATE", "STOP"):
        raise ValueError("Use ISSUE, ESTIMATE or STOP")
    if reg == "sat_dispatch":
        if any(
            r["case"] == row["case"]
            for e in events
            if e.get("register") == reg
            for r in e["rows"]
        ):
            raise ValueError("Work order already dispatched; read back its receipt")
        row["recipient"] = row["recipient"].lower()
        if row["recipient"] not in {
            o[k] for o in jobs.values() for k in ("inbox", "archive")
        }:
            raise ValueError("Unknown port or archive address")
        for lot in "ab":
            row["bidder_" + lot] = canonical_bidder(row["bidder_" + lot], lot.upper())
            row["amount_" + lot] = money(row["amount_" + lot])
    return row


def post_rows(reg, rows, events):
    if reg != "sat_return":
        return
    cells = [c for o in orders() for c in o["cells"]]
    bank = {c["bill"]: c for c in cells}
    spent = Counter()
    for r in movements(events):
        spent[r["origin"]] += r["posted"]
    for r in rows:
        c = bank[r["origin"]]
        r["posted"] = min(int(r["units"]), c["book"] - c["past"] - spent[r["origin"]])
        spent[r["origin"]] += r["posted"]


def validate_bank(row):
    cells = [c for o in orders() for c in o["cells"]]
    if row["origin"] not in {c["bill"] for c in cells} or row["beneficiary"] not in {
        c[k] for c in cells for k in ("oldpay", "newpay")
    }:
        raise ValueError("Unknown original posting or settlement account")
