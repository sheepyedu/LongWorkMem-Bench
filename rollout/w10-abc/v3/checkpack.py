"""Read-only recheck of exported ledgers. Use the corresponding frozen version."""

import json, sys, tempfile
from pathlib import Path
from tasks.w10.paired import measure as me, market as m
from tasks.w10.paired.grade import summary, replay, Corpus, ct, digest
from tasks.w10.paired.proof import solve


def read(f):
    return json.loads(f.read_bytes())


def verify(folder):
    with tempfile.TemporaryDirectory() as tmp:
        corpus = m.disguise(Corpus(Path(tmp) / "corpus", m.p.MATERIAL).generate())
        desk = replay(corpus, folder / "journal.jsonl", Path(tmp) / "desk")
        data = read(folder / "paired.json")
        traces = read(folder / "trace.json")
        assert m.original_score(desk) == read(folder / "grade.json")
        assert data["legacy"] == m.original_score(desk)["score"]
        rows = data["pairs"]
        for key, ls in [
            ("combined", rows),
            ("cover", [i for i in rows if i["family"] == "cover"]),
            ("tax", [i for i in rows if i["family"] not in ("cover", "pool")]),
            ("pool", [i for i in rows if i["family"] == "pool"]),
        ]:
            assert data[key] == summary(ls)
        for w in range(1, 6):
            table = data["stages"][str(w)]
            step = traces[w - 1]
            facts, items = me.observations(desk, w)
            assert ct.wire(facts) == ct.wire(table["facts"])
            extracted = step["answers"]
            a = {k for k, f in facts.items() if me.matches(extracted.get(k), f)}
            assert a == set(table["A"])
            for seq, visible in table["seen"].items():
                assert set(visible) == set(step["witness"][seq])
            these = [i for i in rows if i["window"] == w]
            assert len(these) == len(items)
            for it, i in zip(items, these):
                assert it.items() <= i.items()
                target, got = me.actual(desk, w, it)
                assert target == solve(
                    it["family"], it["key"], {k: facts[k]["value"] for k in it["needs"]}
                )
                assert (
                    target == i["target"]
                    and got == i["posted"]
                    and i["C"] == int(got == target)
                )
                assert i["A"] == int(set(i["needs"]) <= a)
                for when, key in [
                    ("first", "B"),
                    ("last", "B_last"),
                    ("submit", "B_submit"),
                ]:
                    n = i[when]
                    assert i[key] == (
                        int(set(i["needs"]) <= set(table["seen"][str(n)]))
                        if n
                        else None
                    )
        print(folder.name, data["legacy"], data["combined"])


if __name__ == "__main__":
    for run in sys.argv[1:] or ["run1", "run2"]:
        verify(Path(run))
