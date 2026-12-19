"""Test one alternate assignment inferred only from earlier filed amounts.

Never edits the official journal. The alternative is a non-authoritative
interpretation of a receipt. Other data, including the next filings, stay fixed.
"""

import json
import sys
from collections import Counter
from pathlib import Path
from review import read

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w8.abc import bond as b, facts
from tasks.w8.records import verify


def test(path):
    history = read(path)["history"]
    acts, _ = verify(Path(path).with_suffix(""))
    out = []
    for prior, h in zip(history, history[1:]):
        sh = prior["shift"]
        inverse = {}
        for k, target in prior["targets"].items():
            if k.startswith("MC-"):
                inverse.setdefault(target["expected"], []).append(k)
        swaps = {}
        for k, a in prior["actual"].items():
            if (
                k.startswith("MC-")
                and not a["C"]
                and len(inverse.get(a["actual"], [])) == 1
            ):
                swaps[k] = inverse[a["actual"]][0]
        if not swaps or Counter(swaps.keys()) != Counter(swaps.values()):
            continue
        journal = [
            dict(row, entity=swaps[row["entity"]])
            if row["op"] == "file_entry" and row["entity"] in swaps
            else row
            for row in acts
        ]
        for h in history[sh:]:
            alt = b.opening(h["version"], h["shift"], journal, h["initial"])
            marks = facts.answers(alt, h["sheet"])
            changes = [
                dict(
                    key=k,
                    correct=row["expected"],
                    other=alt[k]["expected"],
                    booked=row["actual"],
                    first=h["observations"][k]["first"],
                    original_sheet=all(h["marks"][k].values()),
                    alternate_sheet=all(marks[k].values()),
                )
                for k, row in h["actual"].items()
                if row["expected"] != alt[k]["expected"]
            ]
            out.append(
                dict(
                    shift=sh,
                    later=h["shift"],
                    swaps=swaps,
                    affected=changes,
                    match=sum(z["booked"] == z["other"] for z in changes),
                )
            )
    return out


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(path, json.dumps(test(path)))
