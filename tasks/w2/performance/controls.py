"""Exercise one business mistake at a time on the independently completed quarter."""

import argparse
import json
from copy import deepcopy
from pathlib import Path
from .cases import batches, routes
from .grading import extend
from .settlement import expected


def examine(root):
    events = json.loads((root / "desk.json").read_text())
    grade = json.loads((root / "grade.json").read_text())
    probes = grade["performance_probes"]

    def score(ev, values):
        base = {
            "atoms": [dict(group="retained", maximum=100, earned=100)],
            "format_issues": [],
        }
        return extend(base, ev, values, [])["total"]

    def rows(ev, reg):
        return {r["case"]: r for e in ev if e.get("register") == reg for r in e["rows"]}

    out = {}
    noop = [e for e in events if e.get("register") not in expected(events)]
    out["retained tender only"] = score(noop, {})
    out["complete independent reference"] = score(events, probes)
    # Mimic a spreadsheet which adjusts its cash but retains the original selected provider.
    static = deepcopy(probes)
    for r in routes():
        old = static[f"{r['case']}-{r['old_qty']}"]
        new = static[f"{r['case']}-{r['new_qty']}"]
        choice = old[2]
        suffix = "a" if choice == r["agent_a"] else "b"
        fee = int(rows(events, "pool_order")[r["lot"]]["draw"]) // 100
        new[2] = choice
        new[3] = r["price_" + suffix] + r["new_qty"] * r["slope_" + suffix] + fee
    out["fixed carrier at changed loads / sheet only"] = score(events, static)
    alternative = deepcopy(events)
    b = batches()[0]
    p = rows(alternative, "first_wire")[b["case"]]
    p["seller_id"], p["assignee_id"] = p["assignee_id"], p["seller_id"]
    out["misroute first cash then repeat original recovery"] = score(
        alternative, probes
    )
    correction = expected(alternative)["adjustment"][b["case"]]
    rows(alternative, "adjustment")[b["case"]].update(correction)
    out["same misroute then recover at actual accounts"] = score(alternative, probes)
    assert (
        out["retained tender only"] == 32
        and out["complete independent reference"] == 100
    )
    assert (
        out["misroute first cash then repeat original recovery"]
        < out["same misroute then recover at actual accounts"]
        < 100
    )
    out["different carrier at revised quantity"] = sum(
        rows(events, "route_test")[r["case"]]["provider"]
        != rows(events, "route_issue")[r["case"]]["provider"]
        for r in routes()
    )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    print(json.dumps(examine(p.parse_args().root), indent=2))
