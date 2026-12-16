"""Build a portable abc.v1 report from reviewed public observations."""

from pathlib import Path
import json
import sys

from .audit import safe
from .experiment import contract, load
from .measure import metrics
from .tree import closure, records
from .abc_client import digest


def explain(tree):
    """Business labels and file sizes, both independent of model answers."""
    guide = load(Path(__file__).with_name("guide.zh.json"))
    files, _ = records()
    nodes = tree["nodes"]
    for key, n in nodes.items():
        if "op" in n:
            continue
        doc = n["doc_id"]
        if doc.startswith("POL-"):
            title = guide["rules"][key.split("/")[-1]]
        elif doc.startswith("X"):
            family, label = doc.split("-")
            title = guide["families"][family] + " · " + label.title()
        elif doc.startswith(("MOT-", "SECQ-")):
            title = "法院调取要求" if doc.startswith("MOT") else "监管问询原文"
        else:
            title = guide["docs"][doc]
        n.update(
            title=title,
            size=len(files[n["path"]].encode()),
            excerpt_size=len(n["anchor"].encode()),
        )
    paths = {n["path"] for n in nodes.values() if "path" in n}
    for p in tree["points"]:
        obj = p["object"]
        title = guide["special"].get(p["point_id"], guide["special"].get(obj))
        if not title:
            if obj.startswith("XREQ"):
                _, label, slot = obj.split("-")
                purpose = p["action"]["legal_basis_code"] if slot == "03" else slot
                title = label.title() + " · " + guide["extension"][purpose]
            elif obj.startswith("REQ-"):
                title = guide["requests"][int(obj[4:]) - 1]
            else:
                offset = 7 if obj.startswith("SECQ") else 0
                title = guide["hearings"][offset + int(obj.split("-")[1]) - 1]
        leaves = sorted(k for k in closure(nodes, p["root"]) if "path" in nodes[k])
        sources = sorted({nodes[k]["path"] for k in leaves})
        p.update(
            title=title,
            leaves=leaves,
            paths=sources,
            size=sum(len(files[f].encode()) for f in sources),
        )
    return dict(
        rounds=guide["rounds"],
        rules=guide["rules"],
        files={path: files[path] for path in sorted(paths)},
        bytes=sum(len(files[f].encode()) for f in paths),
    )


def report(dest, runs):
    tree, _ = contract()
    guide = explain(tree)
    review_path = dest.with_name("trace-review.json")
    reviews = load(review_path) if review_path.exists() else {}
    data = dict(tree=tree, runs=runs, guide=guide)
    for run in runs:
        name = run["run_id"]
        if name in reviews:
            entry = reviews[name]
            if entry["sha256"] != digest(dest.parent / (name + ".json")):
                raise ValueError("review and run fingerprints differ")
            run["review"] = entry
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
    template = template.replace(
        "__READER__", Path(__file__).with_name("reader.js").read_text()
    )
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
