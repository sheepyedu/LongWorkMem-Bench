"""Only the exact read-only projections of the first branch decision. No model calls."""

import re, json
from pathlib import Path

root = Path(__file__).parent
data = json.loads((root / "titles.json").read_bytes())
pieces = data["parts"]
docs = [
    json.loads(line.split(" | ", 2)[2])
    for line in pieces["69"].splitlines()
    if " | {" in line
]
cases = {d["ticket"]: (d["event_key"], d["batch"]) for d in docs if "ticket" in d}
titles = {
    (d["event"], d["batch"]): d["counterparty_file"]
    for d in docs
    if "counterparty_file" in d
}
legal, latest = {}, {}
for line in pieces["71"].splitlines():
    if not line.startswith("AC-"):
        continue
    a, b, status, cp, home = line.split(",")
    latest[a, b] = cp
    if status == "verified":
        assert (a, b) not in legal
        legal[a, b] = cp


def lookup(reg):
    return {k: reg[titles[e, b], b] for k, (e, b) in cases.items()}


def printed(n):
    return {
        line.split()[0]: line.split()[6]
        for line in pieces[str(n + 49)].splitlines()
        if line.startswith("PX-")
    }


rows = json.loads((root / "run2/paired.json").read_bytes())["pairs"]
calls = json.loads((root / "run2/trace.json").read_bytes())[0]["B"]["receipts"]
assert next(z for z in calls if z["n"] == 31)["request"] == data["hash"]
expected = {x["key"]: x["target"] for x in rows if x["family"] == "owner"}
assert len(cases) == len(titles) == len(legal) == 24
assert lookup(legal) == expected == printed(27)
assert lookup(latest) == printed(26) and set(printed(26).values()) == {"CP-391"}
quotes = {
    k: dict(bank=b, fee_usd=int(a))
    for k, b, a in re.findall(
        r"(PX-\d+) owner CP-\d+ -> (\w+)\s+quote\s+\d+ \+ chg\s+\d+ = (\d+)", pieces["77"]
    )
}
assert len(quotes) == 24 and quotes == {
    x["key"]: x["target"] for x in rows if x["window"] == 1 and x["family"] == "cover"
}
print("verified titles", len(expected), "bank outputs", len(quotes))
