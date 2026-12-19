"""Build the offline W13 reading guide from the public receipts."""

import json
from pathlib import Path

from .recheck import PLANS, aggregate, process
from .worlds import OUT, V7, read, safe, c


def build():
    cases = read(OUT / "cases.json")
    experiments = {}
    for mode in PLANS:
        groups = process(mode, cases)
        for g in groups:
            d = cases[g["number"]]
            for k, arm in g["arms"].items():
                arm["material"] = PLANS[mode][1](d, k).replace(
                    d["summary"], "[[archived_summary]]"
                )
        experiments[mode] = dict(groups=groups, summary=aggregate(groups))
    gaps = read(OUT / "diagnosis.json")
    evidence = {}
    for run in (1, 2):
        t = read(V7 / f"run{run}.json")["tree"]
        for row in gaps:
            if row["run"] != run:
                continue
            for key in row["missing"]:
                n = t["nodes"][key]
                item = {
                    k: n.get(k)
                    for k in ("path", "anchor", "bytes", "title", "visible_round")
                }
                if key in evidence and item != evidence[key]:
                    raise ValueError(key)
                evidence[key] = item
    material = dict(
        cases=cases,
        experiments=experiments,
        gaps=gaps,
        evidence=evidence,
        counter=read(OUT / "counter.json"),
        proof=read(OUT / "witness.json"),
        permits={b: sorted(z) for b, z in zip(c.BOARDS, c.PERMITS)},
    )
    payload = (
        json.dumps(material, ensure_ascii=False, separators=(",", ":"))
        .replace("<", r"\u003c")
        .replace("&", r"\u0026")
    )
    page = (
        Path(__file__)
        .with_name("guide.html.in")
        .read_text()
        .replace("%%DATA%%", payload)
    )
    safe(page.encode(), "report.html")
    (OUT / "report.html").write_text(page)


if __name__ == "__main__":
    build()
