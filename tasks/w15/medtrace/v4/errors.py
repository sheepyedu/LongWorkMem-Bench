"""Sensitivity to visible content returned by tools reporting an error."""

from pathlib import Path
import sys
import json
from ..abc.measure import leaves
from ..abc.tree import evaluate
from ..abc.run import request
from ..common import encode, digest, read_json, write_atomic
from .metrics import locate


def failed(payload):
    for msg in payload["messages"]:
        if not isinstance(msg["content"], list):
            continue
        for b in msg["content"]:
            if b.get("type") == "tool_result" and b.get("is_error"):
                yield b["tool_use_id"], b["content"]


def visible(raw):
    if isinstance(raw, list):
        return "\n".join(x.get("text", "") for x in raw)
    return raw


def review(root, out):
    name = root.name
    rows = [
        json.loads(s) for s in (out / (name + "-pairs.jsonl")).read_text().splitlines()
    ]
    data = read_json(out / (name + "-trace.json"))
    local = {}
    results = {}
    for z in data["rounds"]:
        w = z["w"]
        wire = root / w / "B/wire"
        with (wire / "trace").open() as log:
            for line in log:
                e = json.loads(line)
                if e["type"] == "user":
                    for tid, content in failed(dict(messages=[e["message"]])):
                        local[tid] = visible(content)
        batch = [p for p in rows if p["round"] == w and p["decision"]]
        witnesses = {}
        decisions = {}
        nodes = {k: v for p in batch for k, v in leaves(data, p).items()}
        for m in z["B"]["audit"]:
            rid = w + "." + m["id"]
            hits = set()
            for tid, content in failed(request(wire, m)):
                body = visible(content)
                key = digest(encode([tid, body]))
                if key not in witnesses:
                    equal = local.get(tid) == body
                    witnesses[key] = dict(
                        same=equal,
                        length=len(body.encode()),
                        first=rid,
                        nodes=sorted(
                            k for k, v in nodes.items() if equal and locate(v, body)
                        ),
                    )
                hits.update(witnesses[key]["nodes"])
            for p in batch:
                if p["decision"] != rid:
                    continue
                early = {k for v in witnesses.values() for k in v["nodes"]}

                def test(s):
                    return int(evaluate(data["nodes"], p["root"], s))

                decisions[p["point_id"]] = dict(
                    B=p["B"],
                    plus=test(set(p["context"]) | hits),
                    tools=p["tools"],
                    tools_plus=test(set(p["visits"]) | early),
                    new=sorted((hits & leaves(data, p).keys()) - set(p["context"])),
                )
        results[w] = dict(observed=witnesses, decisions=decisions)
    write_atomic(out / (name + "-failed-tools.json"), encode(results))
    print(
        name,
        len(local),
        "window appearances",
        sum(len(z["observed"]) for z in results.values()),
        "unmatched",
        sum(not x["same"] for z in results.values() for x in z["observed"].values()),
        "extra",
        sum(len(x["new"]) for z in results.values() for x in z["decisions"].values()),
        "B delta",
        sum(
            x["plus"] - x["B"]
            for z in results.values()
            for x in z["decisions"].values()
        ),
        "tool delta",
        sum(
            x["tools_plus"] - x["tools"]
            for z in results.values()
            for x in z["decisions"].values()
        ),
    )


if __name__ == "__main__":
    review(Path(sys.argv[1]), Path(sys.argv[2]))
