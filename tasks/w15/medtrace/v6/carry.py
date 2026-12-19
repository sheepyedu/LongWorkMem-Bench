"""Post-hoc control using the summary delivered in four Run 2 decision requests."""

from pathlib import Path
import re
import sys
from ..common import encode, read_json
from ..abc.tree import require
from ..abc.measure import action
from ..v5.review import load
from .facts import disposition


def diagnose(root):
    summaries = read_json(root / "incidents.json")["common_summary"]
    require(len({(x["block"], x["span"]) for x in summaries}) == 1, "same summary")
    span = summaries[0]["span"]
    m = re.search(
        r"affected lots \(([^)]+)\).*clean lots .*?\(([^)]+)\), (LOT-\d+) .retain_field_notice",
        span,
    )
    require(m is not None, "summary changed")
    by_lot = {}
    for group, kind in zip(m.groups(), ("affected", "clear", "label")):
        for lot in group.split(", "):
            require(lot not in by_lot, "duplicate lot")
            by_lot[lot] = kind
    _, rows = load(root, "run2")
    former = {
        x["submission"]["lot"]: x["submission"] for x in rows if x["round"] == "W06"
    }
    require(set(by_lot) == set(former) and len(former) == 12, "batch")
    out = {}
    for z in summaries:
        w = z["decision"][:3]
        targets = [r for r in rows if r["round"] == w]
        require(
            len(targets) == 12 and {r["decision"] for r in targets} == {z["decision"]},
            w,
        )
        counts = dict(
            n=12,
            class_correct=0,
            same_verb=0,
            stale_quantity=0,
            stale_business=0,
            current_facts=0,
        )
        for r in targets:
            fact = r["facts"]
            lot = fact["lot"]
            old = former[lot]
            new = r["expected"]
            k = fact["finding"]
            coarse = (
                "affected"
                if k in {"positive", "resin", "jacket", "trim", "humid"}
                else "label"
                if k == "label"
                else "clear"
            )
            counts["class_correct"] += coarse == by_lot[lot]
            counts["same_verb"] += new["action"] == old["action"]
            counts["stale_quantity"] += all(
                old[key] == new[key]
                for key in ("action", "monitor_units", "recover_units", "deliver_units")
            )
            counts["stale_business"] += action(r, {**old, "route": fact["route"]})
            # Use the disposition function's representative enum values for the three classes.
            # Supply all fresh, case-specific non-source facts. This is an oracle-assisted upper bound.
            rep = {"affected": "resin", "clear": "retain", "label": "label"}[
                by_lot[lot]
            ]
            revised = disposition({**fact, "finding": rep}, int(w[1:]))
            counts["current_facts"] += all(new[key] == v for key, v in revised.items())
        out[w] = counts
    return out


if __name__ == "__main__":
    print(encode(diagnose(Path(sys.argv[1]))).decode())
