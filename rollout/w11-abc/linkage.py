"""Independent remittance linkage and side-channel checks over the actual three ledgers."""

import csv
from collections import Counter
from pathlib import Path
import json
import sys


def scan(root):
    sheets = []
    for i, prefix in zip("ABC", ("ADV-", "SWF-", "TLY-")):
        with open(Path(root) / ("WIRE-" + i + ".csv")) as f:
            rows = [r for r in csv.reader(f) if r[1].startswith(prefix)]
        assert len(rows) == len({r[1] for r in rows})
        sheets.append(rows)
    counts = Counter()
    ranks = Counter()
    answers = {}
    conditions = {
        "buyer": (2,),
        "gross": (9,),
        "joint": (2, 9, 4, 10),
        "all_except_links": tuple(i for i in range(14) if i not in (1, 11)),
    }
    for path in Path(root).glob("NX-*.eml"):
        line = next(s for s in path.read_text().splitlines() if s.startswith("Ticket "))
        advice = line.split("Envelope ")[1].split(".")[0]
        key = advice
        edges = []
        for tab in sheets:
            (row,) = [r for r in tab if r[1] == key]
            edges.append(row)
            key = row[11]
        counts["tickets"] += 1
        counts["prefix_sweep"] += key.startswith("INV-A-")
        counts["predict_from_account"] += (edges[0][10] == "7721") == key.startswith(
            "INV-A-"
        )
        counts["pay"] += (
            "move the funds" in path.read_text()
            or "Settle the funds" in path.read_text()
        )
        for name, cols in conditions.items():
            group = [r for r in sheets[2] if all(r[k] == edges[0][k] for k in cols)]
            counts[name + "_only"] += len(group) == 1 and group[0][11] == key
            counts[name + "_all_in"] += edges[-1] in group
            if name == "joint":
                ranks["n" + str(len(group))] += 1
                if edges[-1] in group:
                    ranks["printed" + str(group.index(edges[-1]))] += 1
                    ranks[
                        "tally"
                        + str(sorted(group, key=lambda r: r[1]).index(edges[-1]))
                    ] += 1
        answers[path.stem] = [advice] + [r[11] for r in edges]
    print(
        json.dumps(dict(counters=counts, order=ranks, chains=answers), sort_keys=True)
    )


if __name__ == "__main__":
    scan(sys.argv[1])
