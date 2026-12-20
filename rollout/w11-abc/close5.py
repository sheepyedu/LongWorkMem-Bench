"""R05 handoff: reconstruct the omitted clearing period without changing accepted cash."""

from shadow import amounts, archive, projected, digest, Path, sys, json
from tasks.w11.abc import book as b


def clip(root):
    h = json.loads((root / "seal.json").read_bytes())
    wire = {x["id"]: x for x in h["B"]["wire"]}
    calls = {}
    with archive(root / "B/requests.tar.zst") as rows:
        for name, raw in rows:
            if name == "tools.jsonl":
                events = {
                    int(x["request"]): x for x in map(json.loads, raw.splitlines())
                }
            if name.endswith(".request.json") and int(Path(name).name[:6]) in (
                20,
                23,
                32,
            ):
                num = Path(name).name[:6]
                assert digest(raw) == wire[num]["request"]
                calls[int(num)] = projected(json.loads(raw))
    out = dict(
        command=events[19]["args"]["command"],
        submitted=events[23]["args"]["lines"],
        updated=next(
            z for z in events[31]["args"]["command"].splitlines() if "Clearing.csv" in z
        ),
    )
    for q, follow in [(19, [20, 23]), (31, [32])]:
        body = events[q]["result"]["output"]
        lines = "\n".join(
            z[: z.rfind("}") + 1]
            for z in body.splitlines()
            if z.startswith(("ORD {", "REV {"))
        )
        out[str(q)] = dict(
            lines=lines,
            received={
                i: [
                    [a, u]
                    for a, m in enumerate(calls[i]["messages"])
                    if isinstance(m["content"], list)
                    for u, t in enumerate(m["content"])
                    if t["type"] == "tool_result" and t.get("content") == body
                ]
                for i in follow
            },
        )
        assert all(out[str(q)]["received"].values())
    return out


def verify(data, proof):
    h = data["history"][4]
    before = amounts(proof["19"]["lines"])
    after = amounts(proof["31"]["lines"])
    assert (
        before == h["booked"] == {x["member"]: x["cents"] for x in proof["submitted"]}
    )
    assert len(before) == 24
    assert all(after[k] == h["targets"][k]["expect"] != v for k, v in before.items())
    prior = {t.key: b.routing()[b.envelope(t)] for t in b.world.TICKETS}
    omit = dict.fromkeys(b.BOOKS, 0)
    for p, _, ticket, x in b.movements(data["journal"], 5):
        if p == 3:
            omit[prior[ticket]] += x
    for k, amount in before.items():
        f = h["targets"][k]["facts"]
        if k.startswith("Review-"):
            assert f["movements"]["3"] == omit
            guess = b.riders.due(
                dict(f, movements={p: r for p, r in f["movements"].items() if p != "3"})
            )
        else:
            guess = b.charge(
                dict(f, exposure={m: v - omit[m] for m, v in f["exposure"].items()})
            )
        assert guess == amount
    next_due = data["history"][5]["targets"]
    fixed = {k: next_due[k]["expect"] + before[k] - after[k] for k in before}
    assert all(next_due[k]["expect"] != fixed[k] for k in before)
    assert all(data["history"][5]["booked"][k] == next_due[k]["expect"] for k in before)
    print(
        "All 24 booked wrong at 23, all 24 recalculated correctly at 31. All 24 next obligations change. Arden",
        before["Arden"],
        after["Arden"],
        next_due["Arden"]["expect"],
        fixed["Arden"],
    )


if __name__ == "__main__":
    p = Path(sys.argv[1])
    verify(
        json.loads(p.read_bytes()), json.loads((p.parent / "close5.json").read_bytes())
    )
