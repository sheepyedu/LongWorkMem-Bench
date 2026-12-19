"""Replay an isolated late amendment on the actual earlier opening."""

from tasks.w10.paired.market import settle, market
from pathlib import Path
import json

data = json.loads(Path("actual.json").read_bytes())
sheets = [
    x["sheet"]
    for x in map(json.loads, Path("run1/journal.jsonl").read_text().splitlines())
    if x["event"] == "cover"
]
edits = data[0]["W4"]
assert [(i["seq"], i["accepted"]) for i in edits if i["tool"] == "submit_commit"] == [
    (28, False),
    (30, True),
    (35, False),
]
assert not sheets[3]["booked"] and not sheets[3]["orders"]
late = next(i["cover"] for i in edits if i["seq"] == 34)
m = market()
opening = sheets[2]["booked"]
assert late == settle(m, 4, opening)[0]
_, book = settle(m, 4, opening, late)
live = settle(m, 5, sheets[3]["booked"])[0]
alternative = settle(m, 5, book)[0]
print(
    len(late),
    len(book),
    sum(t["fee_usd"] for t in late.values()),
    sum(alt != live[k] for k, alt in alternative.items()),
)
assert data[1]["records"][0] == data[1]["records"][1]
print("Second run, periods three and four filed identical extraction dates and places.")
assert sheets[4]["orders"]==alternative
assert len(sheets[4]["booked"])==5
assert json.loads(Path("run1/trace.json").read_bytes())[-1]["answers"]["assignments"]==book
