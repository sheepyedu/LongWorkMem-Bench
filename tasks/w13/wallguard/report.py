"""Build a portable abc.v1 report from reviewed public observations."""

from pathlib import Path
import json
import sys

from .audit import safe
from .experiment import contract, load
from .measure import metrics


def report(dest, runs):
    tree, _ = contract()
    data = dict(tree=tree, runs=runs)
    for run in runs:
        rows = []
        groups = {}
        after = False
        for w in run["windows"]:
            sent = [r for r in w["wire"]["B"] if "input" in r]
            w["drops"] = [
                {
                    "before": prev["id"],
                    "before_input": prev["input"],
                    "after": cur["id"],
                    "after_input": cur["input"],
                }
                for prev, cur in zip(sent, sent[1:])
                if cur["input"] < prev["input"] * 0.65
            ]
            after |= bool(w["compact"]["B"])
            for item in w["observations"]:
                row = item["pair"]
                rows.append(row)
                point = next(
                    p for p in tree["points"] if p["point_id"] == row["point_id"]
                )
                tags = [w["round"], point["kind"], "after" if after else "before"]
                if point["action"].get("legal_basis_code") == "MOSAIC_MNPI_REDACT":
                    tags.append("mosaic")
                if point["object"] in (
                    "REQ-15",
                    "REQ-34",
                    "briefing subgroup",
                    "XREQ-CAIRN-03",
                    "XREQ-BEACON-03",
                ):
                    tags.append("alias")
                if point["action"].get("legal_basis_code") == "FRE_502B":
                    tags.append("clawback")
                for tag in tags:
                    groups.setdefault(tag, []).append(row)
        run["groups"] = {tag: metrics(rs) for tag, rs in groups.items()}
    template = Path(__file__).with_name("report.html").read_text()
    result = template.replace(
        "__PAYLOAD__",
        json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
            "<", "\\u003c"
        ),
    )
    safe(result.encode(), dest)
    dest.write_text(result)


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    report(
        dest / "report.html",
        [load(dest / (name + ".json")) for name in ["run1", "run2"]],
    )
