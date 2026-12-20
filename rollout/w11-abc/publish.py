"""Build a standalone operator-facing report from paired records and host replay."""

import sys
import json
from pathlib import Path
from review import read, analyze, unbox
from impact import sensitivity
from amounts import measure
from arrears import analyze as reprice
from annotations import annotated


def render(path):
    data = read(path / "findings.json")
    data["runs"] = []
    if data["cycle"] >= 3:
        data["assay"] = read(path / "trials.json")
    for i in (1, 2):
        d = read(path / f"run{i}.json")
        result = analyze(d)
        effects = sensitivity(d)
        h = d["history"]
        for cut in h:
            cut["unbox"] = unbox(cut)
            for k in ("wire", "A_wire"):
                cut.pop(k)
        data["runs"].append(
            dict(
                summary=result,
                annotations=annotated(d) if data["cycle"] >= 3 else None,
                effects=effects,
                history=h,
                amounts=measure(d),
                arrears=reprice(d) if data["cycle"] >= 3 else None,
            )
        )
    html = Path(__file__).with_name("template.html").read_text()
    text = json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    (path / "report.html").write_text(html.replace("__REPORT__", text))


if __name__ == "__main__":
    render(Path(sys.argv[1]))
