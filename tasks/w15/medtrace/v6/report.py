"""Build a file:// report using only the published v6 artifacts."""

from pathlib import Path
import sys
from ..common import encode, read_json, write_atomic
from ..abc.release import clean
from ..v5.review import load
from .review import review


def render(out, prior):
    runs = []
    totals = {}
    for k in ("run1", "run2"):
        trace, rows = load(out, k)
        previous = {r["point_id"]: r for r in load(prior, k)[1]}
        cf = read_json(out / (k + "-interventions.json"))
        notes = review(trace, rows, cf, previous)
        notes["sensitivity"] = (
            read_json(out / (k + "-sensitivity.json"))
            if (out / (k + "-sensitivity.json")).exists()
            else {"matches": {}}
        )
        notes["supplement"] = (
            read_json(out / "supplement.json")[len(runs)]
            if (out / "supplement.json").exists()
            else None
        )
        extra = notes["sensitivity"].get("extra", {})
        notes["sensitivity"]["added"] = [
            r["point_id"]
            for r in rows
            if r["B"] == 0
            and (
                r["point_id"] in notes["sensitivity"]["matches"]
                or set(r["B_missing"]) <= extra.get(r["point_id"], {}).keys()
            )
        ]
        runs.append(dict(trace=trace, rows=rows, cf=cf, review=notes))
        totals[k] = dict(summary=trace["summary"], overall=trace["overall"], **notes)
    write_atomic(out / "summary.json", clean(encode(totals)))
    data = (
        encode(
            dict(
                runs=runs,
                incidents=read_json(out / "incidents.json"),
                carry=read_json(out / "carry.json"),
                probe=read_json(out / "preflight.json"),
                examples=read_json(out / "findings.json"),
            )
        )
        .decode()
        .replace("<", "\\u003c")
    )
    html = Path(__file__).with_suffix(".html").read_text().replace("__DATA__", data)
    write_atomic(out / "report.html", clean(html.encode()))


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    render(dest, dest.parent / "w15-v5")
