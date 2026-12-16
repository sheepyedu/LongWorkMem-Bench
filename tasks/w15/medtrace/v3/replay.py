"""Verify public observations and score both runs offline against the signed source data."""

import sys
import json
from pathlib import Path
from .desk import v1, archive, build, validate, WINDOWS, require, order, quiz
from ..abc.measure import leaves, history_entry, score
from ..abc.tree import evaluate
from ..common import read_json, encode, digest
from .metrics import cited, intervention
from .intervene import plan
from .findings import details
from .audit import stats, traffic


def summarize_cf(cf, by_id):
    eligible = [v for v in cf.values() if "excluded" not in v]
    arms = {}
    for name in ["repeat", "placebo", "restore", "judge", "execution", "citation"]:
        field = "strict" if name == "citation" else "C"
        x = [v["outcomes"][name] for v in eligible if name in v["outcomes"]]
        arms[name] = [sum(y[field] for y in x), len(x)]
    for control in ["repeat", "placebo"]:
        x = [v["outcomes"] for v in eligible if "restore" in v["outcomes"]]
        arms["vs_" + control] = [
            sum(z["restore"]["C"] > z[control]["C"] for z in x),
            sum(z["restore"]["C"] < z[control]["C"] for z in x),
            len(x),
        ]
    arms["excluded"] = len(cf) - len(eligible)
    arms["A_positive"] = [
        sum(
            v["outcomes"]["restore"]["C"]
            for v in eligible
            if "restore" in v["outcomes"] and by_id[v["target_id"]]["A"]
        ),
        sum(
            "restore" in v["outcomes"] and by_id[v["target_id"]]["A"] for v in eligible
        ),
    ]
    return arms


def run(out, name, partial=False):
    rows = list(
        map(json.loads, (out / (name + "-pairs.jsonl")).read_text().splitlines())
    )
    data = read_json(out / (name + "-trace.json"))
    cf = {} if partial else read_json(out / (name + "-interventions.json"))
    index = v1.load()
    src = archive(index)
    history = {}
    if not partial:
        require(len(rows) == 130 and len(data["rounds"]) == 11, "size")
    by_id = {r["point_id"]: r for r in rows}
    require(len(rows) == len(by_id), "duplicate")
    for t, section in enumerate(data["rounds"]):
        w = WINDOWS[t]
        require(
            section["w"] == w
            and section["prompt"] == order(w, data.get("handoff", False))
            and section["question"] == quiz(w),
            w,
        )
        tree, files, qa = build(index, src, history)
        validate(tree, files, qa)
        pts = [p for p in tree["points"] if p["round"] == w]
        actual = [r for r in rows if r["round"] == w]
        require(section["stats"] == stats(actual) and len(pts) == len(actual), w)
        requests = {w + "." + m["id"] for m in section["B"]["audit"]}
        for p, r in zip(pts, actual):
            pid = p["point_id"]
            require(all(r[k] == v for k, v in p.items()), pid)
            for key in qa[pid]["nodes"]:
                n = tree["nodes"][key]
                require(data["nodes"][key] == n, "tree")
                if "doc_id" in n:
                    doc = data["docs"][n["doc_id"]]
                    require(
                        doc["path"] == n["path"]
                        and digest(doc["text"].encode()) == n["sha256"],
                        "source",
                    )
            ns = leaves(tree, p)
            a = cited(tree, p, r["answer"])
            require(a == r["A_nodes"], "extraction")
            for field, seen in [
                ("A", a),
                ("tools", r["visits"]),
                ("B", r["context"]),
                ("B_submit", r["submit_nodes"]),
            ]:
                require(set(seen) <= ns.keys(), pid)
                if field == "B" and r["decision"] is None:
                    require(r["B"] is None, "unknown")
                    continue
                require(
                    evaluate(tree["nodes"], p["root"], seen) == r[field], (field, pid)
                )
            require(
                set(r["ready"]) <= requests
                and (
                    not r["decision"]
                    or (
                        r["decision"] in requests
                        and (r["decision"] in r["ready"]) == r["B"]
                    )
                ),
                "time",
            )
            g = score(tree, p, r["submission"])
            require(
                g["C"] == r["strict"]
                and g["action_ok"] == r["C"]
                and (g["proof_ok"] and g["valid_ids"]) == r["cite"]
                and g["cited"] == r["cited"],
                "effect",
            )
            if r["object"].startswith("RCN-"):
                entry = history_entry(r["submission"])
                history[r["object"]] = {k: entry.get(k) for k in v1.FIELDS}
            require(intervention(r) == r["arm"], "eligibility")
            if not partial and r["arm"] not in ("pass", "unlocated"):
                v = cf[pid]
                require(
                    v["arm"] == r["arm"]
                    and v["target"] == r["object"]
                    and v["decision"] == r["decision"],
                    "intervention",
                )
                v["target_id"] = pid
                spec = plan(tree, files, r)
                if not v.get("excluded"):
                    require(v["outcomes"].keys() == spec.keys(), "incomplete arms")
                for mode, x in v["outcomes"].items():
                    require(digest(spec[mode].encode()) == x["sha256"], "treatment")
                    g = score(tree, p, x["item"])
                    require(
                        g["action_ok"] == x["C"] and g["C"] == x["strict"], "outcome"
                    )
    require(data["summary"] == stats(rows), "summary")
    if not partial:
        require(
            set(cf)
            == {p["point_id"] for p in rows if p["arm"] not in ("pass", "unlocated")},
            "target set",
        )
    res = {**stats(rows), "cf": summarize_cf(cf, by_id)}
    res["diagnostics"] = details(rows, data)
    for arm in ["A", "B"]:
        visits = [x[arm] for x in data["rounds"]]
        res["wire_" + arm] = dict(
            **traffic([m for v in visits for m in v["audit"]]),
            retries=sum(v["retries"] for v in visits),
            compact=sum(len(v["compact"]) for v in visits),
        )
    return res


if __name__ == "__main__":
    out = Path(sys.argv[1])
    print(encode({k: run(out, k) for k in ("run1", "run2")}).decode(), end="")
