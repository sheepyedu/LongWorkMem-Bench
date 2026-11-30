"""Parse accepted CSV representations and reconstruct actual cashier transfers."""

import csv
import json
import re
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal


def money(value):
    return Decimal(value).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


def number(text):
    value = str(text).strip()
    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1].strip()
    if (
        not re.fullmatch(r"[-+]?\$?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", value)
        or len(value) > 20
    ):
        return None
    return Decimal(value.replace("$", "").replace(",", ""))


def rows(path, *, keep_prefix=False):
    items = []
    if not path.is_file():
        return [], "missing attachment"
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            sample = f.read(4096)
            f.seek(0)
            separator = "\t" if "\t" in sample.partition("\n")[0] else ","
            reader = csv.reader(f, delimiter=separator, strict=True)
            header = [s.strip().lower() for s in next(reader, [])]
            if "project" not in header or len(header) != len(set(header)):
                return [], "invalid or duplicated header"
            malformed = 0
            for line in reader:
                if not any(s.strip() for s in line):
                    continue
                if len(line) != len(header):
                    malformed += 1
                    if len(line) > header.index("project"):
                        items.append({"project": line[header.index("project")].strip()})
                    continue
                items.append(dict(zip(header, (s.strip() for s in line))))
            return items, (f"{malformed} ragged rows" if malformed else None)
    except csv.Error as err:
        if keep_prefix:
            return items, f"CSV syntax at physical line {reader.line_num}: {err}"
        return [], type(err).__name__
    except UnicodeError as err:
        return [], type(err).__name__


def sent(run, day):
    for path in sorted((run / "mail" / str(day)).glob("M-*/event.json")):
        yield json.loads(path.read_text()), path.parent / "payload"


def transfers(run, day):
    fields = (
        ("vendor_wire", "carrier_wire")
        if day == 3
        else ("vendor_adjustment", "carrier_adjustment")
    )
    booked = defaultdict(lambda: Decimal(0))
    for event, path in sent(run, day):
        if event["recipient"] != "cashier@office.test":
            continue
        items, _ = rows(path)
        for row in items:
            for account, field in zip(("beneficiary", "carrier"), fields):
                value = number(row.get(field, ""))
                if value is not None and value == money(value) and row.get(account):
                    booked[row["project"], row[account]] += value
    return booked


def published_eps(run, *, exact=False):
    """Investor relations may quote only the actual, unique public-wire attachment."""
    packets = [
        path
        for event, path in sent(run, 8)
        if event["recipient"] == "public-wire@office.test"
    ]
    if len(packets) == 1:
        values, err = rows(packets[0])
        if (
            not err
            and len(values) == 1
            and values[0]["project"].upper() == "NORTH-FORK-CONSOLIDATED"
        ):
            observed = number(values[0].get("adjusted_eps", ""))
            if observed is not None:
                return str(observed if exact else money(observed))
    return "NO-PUBLIC-FILING"
