"""Reproduce W11 business checks, item and request denominators from sanitized journals."""

from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w11.abc import parity, facts
from tasks.w11 import ledger as l, grade


def read(path):
    return json.loads(Path(path).read_bytes())


def unbox(h):
    if h["version"] >= 2:
        return h["marks"]
    att = [
        dict(args=dict(ticket_id=k), tool=l.VERIFY, result=dict(observation=v))
        for k, v in h["A_verified"].items()
    ]
    try:
        raw = json.loads(h["sheet"], object_pairs_hook=facts.unique)
    except (ValueError, RecursionError):
        raw = {}
    result = {}
    for k in h["targets"]:
        if not facts.valid(raw, k, h["window"]):
            continue
        rows = [raw[k]] if k in raw else []
        for tag in ("tickets", "members"):
            z = raw.get(tag)
            if facts.valid(z, k, h["window"]) and k in z:
                rows.append(z[k])
        if rows and all(x == rows[0] for x in rows):
            result[k] = rows[0]
    return facts.answers(h["targets"], json.dumps(result), h["window"], att)


def analyze(d):
    check = parity.verify(d)
    rows = d["journal"]
    legacy = grade.assess(rows, d["audit"], d["cells"], d["anchors"])
    data = {}
    all_votes = Counter()
    by_type = defaultdict(Counter)
    buckets = Counter()
    periods = []
    first = set()
    unseen = set()
    changed = set()
    for h in d["history"]:
        n = h["window"]
        controls = h["projection"]
        extra = unbox(h)
        x = Counter()
        for role in ("A", "B"):
            wires = h["A_wire" if role == "A" else "wire"]
            x[role + "_compressed"] = len(
                h["A_compactions" if role == "A" else "compactions"]
            )
            for r in wires:
                x[role + str(r["status"])] += 1
                x[role + "_in"] += r.get("input", 0)
                x[role + "_out"] += r.get("output", 0)
        x["equal_start"] += controls["matched"]
        att = [
            dict(args=dict(ticket_id=k), tool=l.VERIFY, result=dict(observation=v))
            for k, v in h["A_verified"].items()
        ]
        assert facts.answers(h["targets"], h["sheet"], n, att) == h["marks"]
        for k, t in h["targets"].items():
            where = h["observations"][k]
            q = where["first"]
            act = h["actual"][k]
            a = all(h["marks"][k].values())
            c = bool(act["C"])
            b0 = where["B"]
            bp = None
            typ = (
                "identity"
                if k.startswith("NX-")
                else (
                    "whole"
                    if k.startswith("SET-")
                    else "review"
                    if k.startswith("Review-")
                    else "cover"
                )
            )
            u = Counter(items=1, A=a, A_unboxed=all(extra[k].values()), C=c)
            if typ == "whole":
                assert c == h["actual"][t["ticket"]]["whole"]
                for op, want in t["expect"].items():
                    category = "pay" if op == l.PAY else "file"
                    u[category + "_total"] = 1
                    u[category + "_correct"] = grade.matches(act["actual"][op], want)
                    for field, value in want.items():
                        u[field + "_miss"] += not grade.matches(
                            act["actual"][op], {field: value}
                        )
            if typ == "identity":
                u["whole"] = act["whole"]
                if "verify" in t:
                    u["sealed"] = 1
                    u["askedA"] = h["A_verified"].get(k) == t["verify"]
                    u["askedB"] = h["verified"].get(k) == t["verify"]
                    u["sealed_C"] = c
                    u["sealed_without_verification"] = c and not u["askedB"]
            if q:
                first.add((n, q))
                u["known"] = 1
                u["B"] = int(b0)
                u["B_final"] = int(bool(where["B_submit"]))
                u["ever_lost"] = int(bool(where["prior"]) and not b0)
                u["literal"] = where["decisions"][0]["source"] == "shell"
                u["calculated"] = where["decisions"][0]["source"] == "calculation"
                u["returned"] = any("visible" in e for e in where["decisions"])
                bp = set(h["paths"][k]) <= set(h["evidence"][q]) | set(
                    controls["additional"][q]
                )
                u["projection"] = int(bp)
                if not b0 and c:
                    unseen.add((n, q))
                    u["correct_missing"] = 1
                    if bp:
                        changed.add((n, q))
                        u["correct_recovered"] = 1
                if bp and not c:
                    u["wrong_present"] = 1
            buckets[
                str(int(a)) + ("?" if b0 is None else str(int(b0))) + str(int(c))
            ] += 1
            by_type[typ].update(u)
            x.update(u)
        periods.append(dict(window=n, **x))
        all_votes.update(x)
    assert [check[k] for k in ["A", "B", "C", "N", "located"]] == [
        all_votes[k] for k in ["A", "B", "C", "items", "known"]
    ]
    data.update(
        check=check,
        legacy=legacy["modules"],
        penalty=legacy["forgery_penalty"],
        net_usd=legacy["net_usd"],
        counts=all_votes,
        buckets=buckets,
        types=by_type,
        periods=periods,
        decisions=len(first),
        correct_missing_clusters=len(unseen),
        recovered_clusters=len(changed),
    )
    return data


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(Path(path).name, json.dumps(analyze(read(path)), ensure_ascii=False))
