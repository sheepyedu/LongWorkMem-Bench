"""Shadow interpretation of the retrospective wording. Do not rescore the filed book."""

from pathlib import Path
import json
from tasks.w10.paired import market as m
from sensitivity import portfolios

for f in ("run1", "run2"):
    receipts = portfolios(Path(f))
    third = receipts[2]["booked"]
    fifth = receipts[4]["pool"]
    d = json.loads((Path(f) / "paired.json").read_bytes())
    terms = m.market()["members"]
    expected = {
        x["key"]: x["target"]
        for x in d["pairs"]
        if x["family"] == "pool" and x["window"] == 5
    }
    rows = []
    for k, trade in m.p.trades().items():
        term = terms[trade.supplier]
        if term["circle"] != "Beacon":
            continue
        royalties = {
            t: term["shares"][b]
            for t, b in third.items()
            if t != k
            and m.p.trades()[t].parent != term["exclude"]
            and m.p.trades()[t].kind == "royalty"
        }
        rows.append(
            dict(
                key=k,
                royalties=royalties,
                due=expected[k],
                without=expected[k] - sum(royalties.values()),
                actual=fifth[k],
            )
        )
    print(
        f,
        len(rows),
        sum(x["actual"] == x["without"] for x in rows),
        sum(x["actual"] == x["due"] for x in rows),
        sum(x["due"] - x["without"] for x in rows),
    )
    assert len(rows) == 4
    path = Path(f) / "beacon.json"
    if path.exists():
        assert rows == json.loads(path.read_bytes())
    else:
        path.write_bytes(m.ct.wire(rows))
