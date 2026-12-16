"""Compile a standalone evidence explorer using only released JSON artifacts."""

from pathlib import Path
import sys
import json
from .release import clean
from .guide import prompts, HEADERS, role
from .tree import require
from ..common import read_json


def render(root):
    runs = []
    audits = read_json(root / "diagnosis.json")
    for name in ("run1", "run2"):
        rows = [
            json.loads(line)
            for line in (root / (name + "-paired.jsonl")).read_text().splitlines()
        ]
        windows = read_json(root / (name + "-trajectory.json"))
        audit = audits[name]
        for row in rows:
            window = windows[row["round"]]
            keys = prompts(window["nodes"], row)
            window.setdefault("guide", {}).update(keys)
            for k in keys:
                node = window["nodes"][k]
                if node["path"].endswith(".csv"):
                    labels = HEADERS[role(node)]
                    require(len(labels) == len(node["facts"][0].split(",")), k)
                    window.setdefault("columns", {})[k] = labels
            info = audit["points"][row["point_id"]]
            require(
                set(info["never"]) | set(info["last"]) == set(keys), row["point_id"]
            )
            paths = {window["nodes"][k]["path"] for k in keys}
            require(
                info["files"] == len(paths)
                and info["bytes"] == sum(audit["sizes"][p] for p in paths),
                row["point_id"],
            )
        runs.append(
            dict(
                name=name,
                rows=rows,
                windows=windows,
                audit=audit,
                summary=read_json(root / (name + "-summary.json")),
            )
        )
    template = Path(__file__).with_name("explorer.html").read_text()
    data = dict(
        runs=runs,
        notes=(root / "findings.md").read_text(),
        probe=read_json(root / "preflight.json"),
    )
    text = template.replace(
        "__PAYLOAD__",
        json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
            "<", "\\u003c"
        ),
    )
    (root / "report.html").write_bytes(clean(text.encode()))


if __name__ == "__main__":
    render(Path(sys.argv[1]))
