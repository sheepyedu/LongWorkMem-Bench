"""Read a public Meridian evidence package and recheck each paired decision.

python rollout/w8-abc/review.py rollout/w8-abc/v1/run*.json
"""

from collections import Counter
import sys
import json
from pathlib import Path


def read(p):
    return json.loads(Path(p).read_bytes())


def rows(history):
    for h in history:
        for k, score in h["actual"].items():
            obs = h["observations"][k]
            yield dict(
                window=h["shift"],
                key=k,
                bank=h["targets"][k].get("bank", k),
                family="security"
                if k.startswith("BA-")
                else "mutual"
                if k.startswith("PC-")
                else "duty"
                if k.startswith("DC-")
                else "entry",
                A=int(all(h["marks"][k].values())),
                **score,
                **obs,
            )


def digest(data):
    pairs = list(rows(data["history"]))

    def metrics(cases):
        visible = [p for p in cases if p["B"] is not None]
        agg = {"items": len(cases), "located": len(visible)}
        for k in ("A", "B", "C", "B_submit", "B_open"):
            agg[k] = [
                sum(bool(p[k]) for p in cases),
                sum(p[k] is not None for p in cases),
            ]
        agg["first_calls"] = len({(p["window"], p["first"]) for p in visible})
        agg["B_when_A"] = [
            sum(p["B"] and p["A"] for p in visible),
            sum(p["A"] for p in visible),
        ]
        agg["buckets"] = dict(
            Counter(
                f"{p['A']}{int(p['B']) if p['B'] is not None else '?'}{p['C']}"
                for p in cases
            )
        )
        agg["absent"] = sum(p["actual"] is None for p in cases)
        agg["lost"] = sum(not p["B"] and bool(p["prior"]) for p in visible)
        agg["missing_then_correct_requests"] = len(
            {(p["window"], p["first"]) for p in visible if not p["B"] and p["C"]}
        )
        return agg

    result = {"all": metrics(pairs)}
    for name in ("entry", "security"):
        result[name] = metrics([p for p in pairs if p["family"] == name])
    if any(p["family"] == "mutual" for p in pairs):
        result["mutual"] = metrics([p for p in pairs if p["family"] == "mutual"])
    if any(p["family"] == "duty" for p in pairs):
        dc = [p for p in pairs if p["family"] == "duty"]
        result["duty"] = metrics(dc)
        result["duty"]["legs"] = {
            k: sum(p[k + "expected"] == p[k + "actual"] for p in dc)
            for k in ("", "draw_")
        }
    result["legacy"] = data.get("legacy", {}).get("total")
    for role in ("A", "B"):
        wires = [
            q
            for h in data["history"]
            for q in h[("A_" if role == "A" else "") + "wire"]
        ]
        result[role] = dict(
            status=dict(Counter(str(z["status"]) for z in wires)),
            compactions=sum(
                len(h[("A_" if role == "A" else "") + "compactions"])
                for h in data["history"]
            ),
            **{k: sum(z.get(k, 0) for z in wires) for k in ["input", "output"]},
        )
    return result


def verify(data):
    from decimal import Decimal

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from tasks.w8.abc import facts

    held = {}
    for sh, h in enumerate(data["history"], 1):
        assert h["shift"] == sh
        assert facts.answers(h["targets"], h["sheet"]) == h["marks"]
        assert h["initial"] == (held or dict.fromkeys(h["initial"], 0))
        held = h["initial"].copy()
        wires = {v["id"]: v for v in h["wire"]}
        for k, u in h["targets"].items():
            a = h["actual"][k]
            f = h["targets"][u.get("bank", k)]["facts"]
            if k.startswith("DC-"):
                from tasks.w8.abc.duty import solve

                cents, draw = solve(
                    f, Decimal(h["targets"][u["shipment"]]["expected"]) / 100
                )
                assert draw == u["draw_expected"] == a["draw_expected"]
                booked = next(
                    (
                        r
                        for r in h["accepted"]
                        if r["op"] == "file_entry" and r["entity"] == u["shipment"]
                    ),
                    {},
                )
                assert all(
                    a[y] == (int(Decimal(str(booked[x])) * 100) if booked else None)
                    for x, y in (("draw", "draw_actual"), ("paid", "actual"))
                )
            elif k.startswith("PC-"):
                assert int(Decimal(f["held"]) * 100) == held[k]
                cents = -held[k]
                assert len(f["shares"]) == 5 * min(2, sh - 1)
                for name, rate in f["shares"].items():
                    bank, at = name.split("/")
                    draw = int(Decimal(f["draws"][name]) * 100)
                    past = data["history"][int(at) - 1]
                    assert (
                        sum(past["targets"][bank]["facts"]["units"].values())
                        == f["volume"][name]
                    )
                    assert draw == sum(
                        int(Decimal(str(a["draw"])) * 100)
                        for a in past["accepted"]
                        if a["op"] == "file_entry"
                        and past["targets"][a["entity"]]["bank"] == bank
                    )
                    cents += ((draw + 100 * f["volume"][name]) * rate + 5000) // 10000
            else:
                amt = (
                    Decimal(str(f["opening"]))
                    + Decimal(str(f["releases"]))
                    - Decimal(f["drawn"])
                )
                cents = int(amt * 100)
                if k in held:
                    assert int(Decimal(f["held"]) * 100) == held[k]
                    cents += (
                        sum(q * f["prices"][i] for i, q in f["units"].items()) - held[k]
                    )
            if k in held:
                if a["actual"] is not None:
                    held[k] += a["actual"]
                    assert held[k] >= 0
            assert cents == a["expected"] == u["expected"] and a["C"] == int(
                a["actual"] == cents and a.get("draw_actual") == a.get("draw_expected")
            )
            obs = h["observations"][k]
            path = h["paths"][k]
            assert len(set(path)) == len(path) and set(path) <= h["leaves"].keys()
            for phase, metric in [("first", "B"), ("submit", "B_submit")]:
                n = obs[phase]
                if n:
                    assert wires[n]["status"] == 200
                    ev = h["evidence"][n]
                    missing = [t for t in path if t not in ev]
                    assert (not missing) == obs[metric]
                    if phase == "first":
                        assert obs["missing"] == missing
                    for leaf, hit in ev.items():
                        if hit["kind"] == "tool_dict":
                            assert any(
                                label == leaf and rec["projection"] == hit["projection"]
                                for label, rec in facts.typed_hits(
                                    {leaf: h["leaves"][leaf]},
                                    {
                                        "messages": [
                                            {
                                                "role": "user",
                                                "content": [
                                                    {
                                                        "type": "tool_result",
                                                        "content": hit["projection"],
                                                    }
                                                ],
                                            }
                                        ]
                                    },
                                )
                            )
                        assert (
                            facts.norm(h["leaves"][leaf]["body"]) == hit["normalized"]
                        )
                else:
                    assert obs[metric] is None
        assert held == h["held"]
    if data.get("legacy"):
        assert len(data["history"]) == 14
        legacy = data["legacy"]
        assert len(legacy["checks"]) == 906
        assert round(sum(c["points"] for c in legacy["checks"]), 5) == legacy["total"]
        by = {c["item"]: c for c in legacy["checks"]}
        for p in rows(data["history"]):
            if p["family"] == "entry":
                assert by["opening." + p["key"]]["passed"] == bool(p["C"])
            if p["family"] == "duty":
                assert by["cash." + p["key"][3:]]["passed"] == (
                    p["actual"] == p["expected"]
                )
    assert digest(data) == data["summary"]
    return data["summary"]


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, json.dumps(verify(read(p)), ensure_ascii=False))
