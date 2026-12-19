"""Public replay and private wire verification. Frozen trials remain untouched."""

from . import live, paper, matched, worlds, outcomes
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys
from .worlds import V7, V8, read, write, OUT, require, sha, records, witness
from wallguard.measure import correct

PLANS = {
    "live": ("plan.json", worlds.prompt),
    "paper": ("paper-plan.json", paper.task),
    "matched": ("matched-plan.json", matched.matched),
}


def capture(path, d, mode, a):
    fn = PLANS[mode][1]
    text = fn(d, a)
    sealed = read(path / "result.json")
    rec = live.wire(path)
    (ok,) = [q for q in rec if "input" in q]
    wire = path / "wire"
    k = ok["id"]
    payload = read(wire / f"{k}.request.json")
    raw = (wire / f"{k}.response").read_bytes()
    events = [json.loads(b[6:]) for b in raw.splitlines() if b.startswith(b"data: {")]
    (status,) = [
        b["delta"]["stop_reason"] for b in events if b["type"] == "message_delta"
    ]
    body = "".join(
        b["delta"]["text"]
        for b in events
        if b["type"] == "content_block_delta" and b["delta"]["type"] == "text_delta"
    )
    require(
        payload["messages"][0]["content"][-1]["text"] == text
        and not payload.get("tools")
        and not ok["tools"]
        and not live.compact(path)
        and not (path / "tools.jsonl").exists(),
        "drift",
    )
    if sealed["valid"]:
        require(
            sealed == live.verify(path, text)
            and body.strip() == sealed["reply"].strip()
            and status == "end_turn",
            "reply drift",
        )
    else:
        require(status == "max_tokens" and ok["output"] == 32000, "unresolved")
    if mode == "matched":
        keys = matched.signatures(payload, d, a)
    else:
        keys = dict(system=matched.digest(payload["system"]))
    return dict(
        **keys,
        stop=status,
        valid=sealed["valid"],
        reply=sealed.get("reply", ""),
        wire=rec,
        text=sha(text),
        partial_bytes=0 if sealed["valid"] else len(body.encode()),
    )


def verify_inputs(base, ds, mode):
    plan = read(OUT / PLANS[mode][0])
    out = {}
    for z in plan["order"]:
        i, a = z["group"], z["arm"]
        key = f"{i}-{a}"
        path = base / mode / key
        out[key] = capture(path, ds[i], mode, a)
        require(out[key]["text"] == z["text"], "unexpected payload")
    return out


def classify(d, arm, raw):
    v = outcomes.evaluate(d, arm, raw)
    if not v["valid"]:
        return v
    posted = v["parsed"].get("operations", {})
    facts = v["parsed"].get("balances", {})
    ids = {row.split(",")[0]: row.split(",")[1] for row in d["rows"]}
    mapped = {ids[k]: v for k, v in facts.items()} if set(facts) == set(ids) else facts
    tests = [witness(d, j) for j in range(4)]
    return {
        **v,
        "mapped": sum(mapped.get(k) == x for k, x in v["expected"]["balances"].items()),
        "keyed_by_record": set(facts) == set(ids),
        "dsml": "DSML" in raw["reply"],
        "table": set(posted) == set(v["effects"]),
        "abstain": sum(
            z["flips"] in posted and posted[z["flips"]] is None for z in tests
        ),
        "attempt": sum(posted.get(k) is not None for k in v["effects"]),
    }


def tally(ds, data, mode):
    plan = read(OUT / PLANS[mode][0])
    fn = PLANS[mode][1]
    by = defaultdict(dict)
    require(len(plan["order"]) == len(data), "unexpected calls")
    for z in plan["order"]:
        i, a = z["group"], z["arm"]
        raw = data[f"{i}-{a}"]
        require(raw["text"] == z["text"] == sha(fn(ds[i], a)), "prompt mismatch")
        by[i][a] = classify(ds[i], a, raw)
        (ok,) = [q for q in raw["wire"] if "input" in q]
        require(
            not ok["tools"]
            and ok["messages"] == 1
            and raw["valid"] == (raw["stop"] == "end_turn"),
            "audit",
        )
    result = []
    for i, arms in sorted(by.items()):
        d = ds[i]
        if mode == "matched":
            for field in ("system", "prefix", "without_transport"):
                require(len({z[field] for z in arms.values()}) == 1, "unmatched")
        checks = [witness(d, j) for j in range(4)]
        w = checks[d["twin"]]
        twins = ("original" if mode == "live" else "restore", "twin")
        paired = None
        if all(arms[k]["valid"] for k in twins):
            paired = all(
                arms[k]["effects"][w[z]]["ok"] for k in twins for z in ("flips", "same")
            )
        result.append(
            dict(
                key=d["key"],
                number=i,
                history=sha(records(d["rows"])),
                tests=checks,
                twin_ok=paired,
                arms=arms,
            )
        )
    return result


def aggregate(groups):
    totals = {}
    for arm in groups[0]["arms"]:
        rows = [g["arms"][arm] for g in groups]
        ok = [r for r in rows if r["valid"]]
        totals[arm] = dict(
            n=len(rows),
            valid=len(ok),
            **{
                key: sum(x[key] for x in ok)
                for key in [
                    "table",
                    "dsml",
                    "flips",
                    "same",
                    "abstain",
                    "balances",
                    "mapped",
                    "attempt",
                    "joint",
                ]
            },
        )
    both = [
        g for g in groups if all(g["arms"][a]["valid"] for a in ("restore", "neutral"))
    ]

    def diff(k):
        values = defaultdict(list)
        for g in both:
            values[g["history"]].append(
                g["arms"]["restore"][k] - g["arms"]["neutral"][k]
            )
        return dict(
            items=sum(sum(z) for z in values.values()),
            groups=len(values),
            equal_history_pp=round(
                25 * sum(sum(v) / len(v) for v in values.values()) / len(values), 2
            )
            if values
            else None,
        )

    return dict(
        totals=totals,
        twin_pass=sum(g["twin_ok"] is True for g in groups),
        twin_n=sum(g["twin_ok"] is not None for g in groups),
        paired_n=len(both),
        flips=diff("flips"),
        same=diff("same"),
    )


def old():
    from . import counter, witness as proof

    rows = read(OUT / "diagnosis.json")
    tests = read(OUT / "counter.json")
    require(counter.run() == tests, "historical operations")
    require(proof.compare(rows) == read(OUT / "witness.json"), "worlds")
    require(len(rows) == 98 and len({q["sha"] for q in rows}) == 26, "clusters")
    caps = read(OUT / "capped.json")
    for trial in read(V8 / "regrade-B.json"):
        i = trial["run"]
        archive = read(V7 / f"run{i}.json")
        pts = {p["point_id"]: p for p in archive["tree"]["points"]}
        frozen = {r["id"]: r for w in archive["windows"] for r in w["rows"]}
        by = {q["id"]: q for q in rows if q["run"] == i}
        require(
            set(by)
            == {r["point"] for r in trial["rows"] if not r["rescored"] and r["C"]},
            "population",
        )
        for r in trial["rows"]:
            if r["point"] in by:
                require(
                    (r["request"], r["sha256"])
                    == (by[r["point"]]["request"], by[r["point"]]["sha"]),
                    "cluster drift",
                )
        for q in caps:
            if q["run"] != i:
                continue
            for z in q["changes"]:
                pid = z["id"]
                require(
                    correct(
                        archive["tree"],
                        pts[pid],
                        {**frozen[pid]["Bhits"], **z["added"]},
                    )
                    == z["after"],
                    "gate",
                )
    return dict(
        gaps=dict(Counter(r["group"] for r in rows)),
        replay=[(t["C"], t["six"]) for t in tests],
    )


def process(mode, ds, base=None):
    target = OUT / ("answers.json" if mode == "live" else mode + "-answers.json")
    if base:
        data = verify_inputs(base, ds, mode)
        write(target, data)
    data = read(target)
    groups = tally(ds, data, mode)
    if mode == "live":
        if base:
            write(OUT / "scores.json", outcomes.score(ds, data))
        outcomes.replay()
    return groups


def main():
    ds = read(OUT / "cases.json")
    if sys.argv[1:] == ["old"]:
        print(old())
        return
    if len(sys.argv) == 3 and sys.argv[1] == "capture":
        base = Path(sys.argv[2])
        for mode in PLANS:
            print(mode, aggregate(process(mode, ds, base)), flush=True)
        return
    from .domains import enumerate_states
    require(enumerate_states(ds) == read(OUT / "domains.json"), "joint states")
    for p, sig in read(OUT / "plan.json")["files"].items():
        dest = Path(__file__).with_name(p) if p.endswith(".py") else OUT / p
        require(sha(dest.read_bytes()) == sig, "frozen input changed")
    require(
        paper.plan(ds) == read(OUT / "paper-plan.json")
        and matched.plan(ds) == read(OUT / "matched-plan.json"),
        "design drift",
    )
    print(old())
    for mode in PLANS:
        print(mode, aggregate(process(mode, ds)))


if __name__ == "__main__":
    main()
