"""Post hoc sensitivity to lossless business key joins. Never changes the frozen detector."""

from collections import Counter
from pathlib import Path
import ast
import csv
import json
from io import StringIO
from .metrics import observe
import re
import sys
from ..abc.measure import blocks, leaves
from ..abc.tree import evaluate, require
from ..abc.release import clean
from ..abc.run import request
from ..common import read_json, encode, write_atomic, digest

# Require a single source-attributed line and every member of the named join.
# Exclude the scanner log/bin for plant, account references for unrelated tasks
# are never borrowed. No matching of identifiers across multiple lines.
FIELDS = {
    "生产批次映射": ["PL", "LOT", "QC"],
    "封签运输清单": ["TR", "SL", "PL", "SP", "ST"],
    "运输路线登记": ["EN", "IN", "SL", "TR", "RC"],
}


def keys(n, title):
    if title not in FIELDS:
        return []
    arr = []
    for k in FIELDS[title]:
        vs = re.findall(r"\b" + k + r"-[A-Z0-9]+\b", " ".join(n["facts"]))
        if len(set(vs)) != 1:
            return []
        arr.append(vs[0])
    return [n["doc_id"]] + arr


def as_records(s):
    # Only one flat dictionary per match, never execute commands in a transcript.
    for obj in re.finditer(r"\{[^{}\n]{1,1200}\}", s):
        literal = obj[0]
        if "document_id" not in literal:
            continue
        try:
            record = ast.literal_eval(literal)
        except (SyntaxError, ValueError, RecursionError):
            continue
        if type(record) is dict and all(isinstance(v, str) for v in record.values()):
            yield literal, record


def csv_equivalence(trace, nodes, payload):
    """A dict changes the representation. Require every original data column."""
    todo = {}
    for k, n in nodes.items():
        d = trace["docs"][n["doc_id"]]
        if not d["path"].endswith(".csv") or len(n["facts"]) != 1:
            continue
        matches = []
        for record in csv.DictReader(StringIO(d["text"])):
            record.pop("filing_note", None)
            if record.get("document_id") != n["doc_id"]:
                continue
            if n["facts"][0] in ",".join(record.values()):
                matches.append(record)
        if len(matches) == 1:
            todo[k] = matches[0]
    added = {}
    for i, j, tool, tid, s in blocks(payload):
        if not todo:
            break
        for literal, record in as_records(s):
            for k, expected in list(todo.items()):
                if all(record.get(field) == value for field, value in expected.items()):
                    added[k] = dict(
                        position=[i, j],
                        source=tool or payload["messages"][i]["role"],
                        fields=expected,
                        block=digest(literal.encode()),
                    )
                    del todo[k]
    return added


def variant(row, trace, payload):
    nodes = trace["nodes"]
    have = set(row["context"])
    added = {}
    missing = leaves(trace, row)
    lookup = {}
    for k, n in missing.items():
        if k in have:
            continue
        values = keys(n, trace["docs"][n["doc_id"]]["title"])
        if values:
            lookup[k] = values
    for i, j, tool, tid, s in blocks(payload):
        if not lookup:
            break
        for k, values in list(lookup.items()):
            if values[0] not in s:
                continue
            for text in s.splitlines():
                if len(text) > 950 or not all(x in text for x in values):
                    continue
                if re.search(r"\b(invalid|not|false|wrong|excluded)\b", text, re.I):
                    continue
                if not all(
                    set(re.findall(r"\b" + v.split("-")[0] + r"-[A-F0-9]+\b", text))
                    == {v}
                    for v in values[1:]
                ):
                    continue
                added[k] = dict(
                    request=row["decision"],
                    position=[i, j],
                    keys=values,
                    source=tool or payload["messages"][i]["role"],
                    line_hash=digest(text.encode()),
                )
                del lookup[k]
                break
    full = csv_equivalence(
        trace, {k: v for k, v in missing.items() if k not in have}, payload
    )
    return dict(
        full_rows=full,
        exact_columns=int(evaluate(nodes, row["root"], have | full.keys())),
        original=row["B"],
        relaxed=int(evaluate(nodes, row["root"], have | added.keys() | full.keys())),
        added=added,
    )


def review(root, out):
    data = read_json(out / (root.name + "-trace.json"))
    rows = list(
        map(json.loads, (out / (root.name + "-pairs.jsonl")).read_text().splitlines())
    )
    by_id = {}
    cache = {}
    inherited = {}
    for w in data["rounds"]:
        a = root / w["w"] / "A"
        pts = [p for p in rows if p["round"] == w["w"]]
        _, obs = observe(
            data, pts, a / "wire", read_json(a / "turn.json")["audit"][:1], w["w"]
        )
        for p in pts:
            inherited[p["point_id"]] = sorted(leaves(data, p).keys() & obs[0][1].keys())
    for r in rows:
        if r["B"] is None:
            by_id[r["point_id"]] = dict(
                original=None, relaxed=None, added={}, full_rows={}, exact_columns=None
            )
            continue
        rid = r["decision"]
        w, k = rid.split(".")
        if rid not in cache:
            b = root / w / "B"
            cache = {
                rid: request(b / "wire", read_json(b / "turn.json")["audit"][int(k)])
            }
        result = variant(r, data, cache[rid])
        require(result["relaxed"] >= r["B"], "relaxation")
        by_id[r["point_id"]] = result
    for r in rows:
        original = inherited[r["point_id"]]
        by_id[r["point_id"]].update(
            inherited=original,
            initial_A=int(evaluate(data["nodes"], r["root"], original)),
        )
    write_atomic(out / (root.name + "-sensitivity.json"), clean(encode(by_id)))
    print(
        root.name,
        Counter((r["original"], r["relaxed"]) for r in by_id.values()),
        "extra joins",
        sum(len(r["added"]) for r in by_id.values()),
    )


if __name__ == "__main__":
    review(Path(sys.argv[1]), Path(sys.argv[2]))
