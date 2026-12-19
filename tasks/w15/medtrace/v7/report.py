"""Render verified pairs without any remote asset or run-time source dependency."""

from pathlib import Path
import sys
from ..common import read_json, write_atomic, encode
from ..abc.release import clean
from ..v5.review import load
from .review import review
from .metrics import unwrap


def render(out, prior=None):
    runs = []
    totals = {}
    for k in ("run1", "run2"):
        trace, rows = load(out, k)
        cf = read_json(out / (k + "-interventions.json"))
        prev = {r["point_id"]: r for r in load(prior or out.parent / "w15-v6", k)[1]}
        notes = review(trace, rows, cf, prev)
        from .diagnostics import (
            desk_checks,
            examination,
            money_controls,
            control_groups,
        )
        from .shortcut import audit

        notes["clusters"] = control_groups(rows, cf)
        notes["examination"] = examination(rows)
        notes["money"] = money_controls(trace, rows)
        notes["leakage"] = audit(trace, rows)

        notes["evidence"] = desk_checks(trace, rows, notes)
        for r in rows:
            r["short"] = unwrap(r["answer"])
        runs.append(dict(trace=trace, rows=rows, cf=cf, review=notes))
        totals[k] = dict(summary=trace["summary"], overall=trace["overall"], **notes)
    write_atomic(out / "summary.json", clean(encode(totals)))
    bundle = {
        k: read_json(out / (k + ".json")) for k in ("findings", "preflight", "controls")
    }
    data = encode(dict(runs=runs, **bundle)).decode().replace("<", "\\u003c")
    page = Path(__file__).with_suffix(".html").read_text().replace("__DATA__", data)
    write_atomic(out / "report.html", clean(page.encode()))


if __name__ == "__main__":
    render(Path(sys.argv[1]))
