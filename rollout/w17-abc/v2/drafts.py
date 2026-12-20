"""R2 price selection diagnostic with and without the signed filter before indexing."""

from pathlib import Path
from tasks.w17.paired import book as b
from tasks.w17.common import read
import re, sys, json


def replay(facts, prefilter):
    by = {}
    for w in (1, 2):
        group = {r[1]: r for r in b.terms(w) if not prefilter or r[2] == "signed"}
        by.update({key: val[3:] for key, val in group.items() if val[2] == "signed"})
    result = {}
    free = set(b.BANKS)
    for branch, _, _, _ in b.structure(2)[1]:
        f = facts[branch]
        offers = []
        for bank in free:
            line = b.structure(2)[0][branch][bank]
            if line not in by:
                continue
            flat, bp = by[line]
            amount = f["base"] + f["signed"] + f["reserves"][bank][2]
            offers.append((flat + (amount * bp) // 10000, bank))
        charge, bank = min(offers)
        result[branch] = [bank, charge - f["held"]]
        free.remove(bank)
    return result


def validate(base, excerpt):
    tables = read(excerpt)
    facts = read(base / "paired.json")["stages"]["2"]["facts"]
    x = []
    for n in (28, 30):
        v = tables[str(n)]["text"]
        drafts = {
            p: [h, int(net)]
            for p, h, net in re.findall(
                r"(?m)^\d+\s+(\w+)\s+->(\w+).*?net=\s*([+-]?\d+)", v
            )
        }
        assert drafts == replay(facts, n == 30)
        x.append(drafts)
    assert {
        t["key"]: [t["posted"]["house"], t["posted"]["net"]]
        for t in read(base / "paired.json")["pairs"]
        if t["window"] == 2
    } == x[1]
    print("changed", [p for p in x[0] if x[0][p] != x[1][p]])


if __name__ == "__main__":
    validate(*map(Path, sys.argv[1:]))
