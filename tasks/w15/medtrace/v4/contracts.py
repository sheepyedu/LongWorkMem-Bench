"""Materialize the per-run evidence graph and its exact QA projection."""

from pathlib import Path
import sys
import json
from ..abc.tree import closure, require
from ..common import encode, read_json, write_atomic
from .desk import VERSION, quiz


def export(folder):
    graphs = {}
    sheets = {}
    for run in ("run1", "run2"):
        tr = read_json(folder / (run + "-trace.json"))
        fields = ("object", "round", "root", "expected", "obligation", "kind")
        pts = {}
        qa = {}
        seen = set()
        for line in (folder / (run + "-pairs.jsonl")).read_text().splitlines():
            p = json.loads(line)
            key = p["point_id"]
            pts[key] = {k: p[k] for k in fields}
            ids = sorted(closure(tr["nodes"], p["root"]))
            seen.update(ids)
            qa[key] = dict(question=quiz(p["round"]), reference=p["object"], nodes=ids)
        require(seen == tr["nodes"].keys() and len(qa) == 130, "QA projection")
        graphs[run] = dict(
            version=VERSION, feedback_mode="blind", points=pts, nodes=tr["nodes"]
        )
        sheets[run] = qa
    write_atomic(folder / "evidence_tree.json", encode(graphs))
    write_atomic(folder / "qa.json", encode(sheets))


if __name__ == "__main__":
    export(Path(sys.argv[1]))
