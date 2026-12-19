import csv
import sys
import json
from pathlib import Path

results = []
for i in range(6):
    d = Path(sys.argv[1]) / str(i)
    txt = (d / "desk.txt").read_text()
    q = txt.split("\n\n")
    policy = {k: set(v) for k, *v in [s.split(", ") for s in q[-2].splitlines()[1:]]}
    items = list(csv.DictReader(q[-1].splitlines()))

    def status(side):
        return {
            r["closed_slip"]: r["at_close"]
            for r in csv.DictReader((d / f"close-{side}.txt").read_text().splitlines())
        }

    def actions(m):
        def route(x):
            owner = x["relief" if m[x["companion"]] == "present" else "home"]
            return ("RS" if x["zone"] in policy[owner] else "XE")[x["tray"] == "absent"]

        return "".join(map(route, items))

    a, b = status(0), status(1)
    assert len(a) == len(b) == 4 and len(items) == 8
    (key,) = [k for k in a if a[k] != b[k]]
    x, y = actions(a), actions(b)
    changed = [j + 1 for j in range(8) if x[j] != y[j]]
    kept = [j + 1 for j in range(8) if items[j]["companion"] == key and x[j] == y[j]]
    results.append(
        dict(index=i, first=x, second=y, flip=key, changed=changed, stable=kept)
    )
json.dump(results, sys.stdout)
