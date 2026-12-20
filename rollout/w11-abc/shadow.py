"""Verify a single reviewed script transcript. Never execute archived model code here."""

import ast
import json
from pathlib import Path
import sys
from receipt import archive, digest, projected


def amounts(s):
    data = {}
    for row in s.splitlines():
        if row.startswith(("ORD {", "REV {")):
            prefix = "Review-" if row.startswith("REV ") else ""
            for name, value in ast.literal_eval(row[4:]).items():
                assert type(value) is int
                data[prefix + name] = value
    assert len(data) == 24
    return data


def clip(root):
    cut = root / "R03"
    seal = json.loads((cut / "seal.json").read_bytes())
    h = seal["B"]
    wire = {w["id"]: w for w in h["wire"]}
    views = {}
    with archive(cut / "B/requests.tar.zst") as files:
        for name, raw in files:
            if name == "tools.jsonl":
                (event,) = [
                    e
                    for e in map(json.loads, raw.splitlines())
                    if e["request"] == "000025"
                ]
                out = event["result"]["output"]
            elif name.endswith(".request.json") and Path(name).name[:6] in (
                "000025",
                "000026",
                "000043",
            ):
                req = Path(name).name[:6]
                assert digest(raw) == wire[req]["request"]
                views[req] = projected(json.loads(raw))
    loc = {}
    for req, body in views.items():
        loc[req] = [
            [i, j]
            for i, m in enumerate(body["messages"])
            if isinstance(m["content"], list)
            for j, t in enumerate(m["content"])
            if t.get("type") == "tool_result" and t.get("content") == out
        ]
    assert not loc["000025"] and loc["000026"] and loc["000043"]
    assert h["booked"] == amounts(out)
    assert all(
        not h["observations"][k]["B"]
        and seal["actual"][k]["C"]
        and h["observations"][k]["first"] == "000043"
        for k in h["booked"]
    )
    code = "\n".join(event["args"]["command"].splitlines()[1:-1]) + "\n"
    return dict(
        requests={k: wire[k]["request"] for k in loc},
        positions=loc,
        script=code,
        output=out,
    )


def verify(folder, run):
    rec = json.loads((folder / "shadow.json").read_bytes())
    base = amounts(rec["output"])
    assert base == json.loads(run.read_bytes())["history"][2]["booked"]
    tests = rec["tests"]
    assert tests["unchanged"] == base
    for k in base:
        assert tests[k] == dict(base, **{k: base[k] - 1})
    print(
        "R03, run 1. Both schedules match all 24 signed amounts. Single-cent controls:",
        len(base),
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]).parent, Path(sys.argv[1]))
