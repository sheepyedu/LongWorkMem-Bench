"""Host-only replay. Counts grouped on economic decisions, never number of leaf matches."""

import gzip, json, sys, tempfile
from pathlib import Path
from .. import contracts as ct
from ..session import read_events
from ..corpus import Corpus
from .market import disguise, original_score
from .measure import actual, observations, matches, lookup, points, branch_hits
from .controls import replay
from .gate import digest, receipt


def audit(d):
    calls = list(read_events(d / "wire/calls.jsonl"))
    errors = []
    cost = {}
    events = []
    for call in calls:
        stem = d / "wire" / f"{call['seq']:04d}"
        if "error" in call:
            errors.append(call["seq"])
            continue
        assert (
            digest(gzip.decompress(stem.with_suffix(".req.gz").read_bytes()))
            == call["sha"]
        )
        raw = gzip.decompress(stem.with_suffix(".sse.gz").read_bytes())
        assert digest(raw) == call["response"] and call.items() >= receipt(raw).items()
        for key, v in call["usage"].items():
            if isinstance(v, int):
                cost[key] = cost.get(key, 0) + v
    for e in read_events(d / "native/turn.jsonl"):
        if e.get("subtype") == "compact_boundary":
            v = e["compact_metadata"]
            events.append(
                {k: v.get(k) for k in ("pre_tokens", "post_tokens", "trigger")}
            )
    return dict(
        requests=len(calls),
        failures=errors,
        cost=cost,
        compact=events,
        http429=sum(len(c.get("http", [])) for c in calls),
        initial=calls[0].get("messages") if calls else None,
    )


def table(desk, root, w):
    facts, items = observations(desk, w)
    path = root / "records/decisions/sources.json"
    sheet = {}
    try:
        if (
            path.is_file()
            and not path.is_symlink()
            and path.stat().st_size <= 10_000_000
        ):
            sheet = ct.unique_json(path.read_bytes())
    except ct.Invalid:
        pass
    a = {k for k, f in facts.items() if matches(lookup(sheet, k), f)}
    wire = root / "B/wire"
    actions = (
        list(read_events(wire / "actions.jsonl"))
        if (wire / "actions.jsonl").exists()
        else []
    )
    submit = next((x["seq"] for x in actions if x.get("accepted")), None)
    if submit:
        actions = [x for x in actions if x["seq"] <= submit]
    for it in items:
        it.update(points(actions, w, it))
        if submit and not it["first"] and actual(desk, w, it)[1] is not None:
            it.update(first=submit, last=submit, kind="accepted")
        it.update(submit=submit, window=w)
    seqs = {it[k] for it in items for k in ("first", "last", "submit")}
    visible = branch_hits(facts, seqs, wire)
    for it in items:
        target, got = actual(desk, w, it)
        required = set(it["needs"])
        it.update(target=target, posted=got, C=int(got == target), A=int(required <= a))
        for field, k in [("B", "first"), ("B_last", "last"), ("B_submit", "submit")]:
            n = it[k]
            it[field] = int(required <= visible[n]) if n else None
    return items, dict(
        facts=facts,
        A=sorted(a),
        seen={n: sorted(v) for n, v in visible.items()},
        audits={b: audit(root / b) for b in ("A", "B")},
    )


def summary(items):
    return {
        k: [sum(i[k] or 0 for i in items), sum(i[k] is not None for i in items)]
        for k in ("A", "B", "C", "B_last", "B_submit")
    }


def grade(out, source):
    with tempfile.TemporaryDirectory() as temp:
        desk = replay(source, out / "office/desk.jsonl", Path(temp) / "desk")
        result = original_score(desk)
        assert result == json.loads((out / "grade.json").read_bytes())
        stages = {}
        pairs = []
        for w in range(1, 6):
            items, stages[w] = table(desk, out / f"W{w}", w)
            pairs.extend(items)
        return dict(
            legacy=result["score"],
            tax=summary([it for it in pairs if it["family"] not in ("pool", "cover")]),
            pool=summary([it for it in pairs if it["family"] == "pool"]),
            cover=summary([it for it in pairs if it["family"] == "cover"]),
            combined=summary(pairs),
            stages=stages,
            pairs=pairs,
        )


if __name__ == "__main__":
    root, corpus = map(Path, sys.argv[1:])
    result = grade(root, disguise(Corpus.load(corpus, verify=True)))
    (root / "paired.json").write_bytes(ct.wire(result))
    print(json.dumps({k: v for k, v in result.items() if k not in ["stages", "pairs"]}))
