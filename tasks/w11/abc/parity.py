"""Replay signed entries, cuts and all business results. Calc cells are frozen inputs."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import json
import hashlib
from .. import ledger as l, grade
from . import book as b


def verify(d):
    with TemporaryDirectory() as tmp:
        p = Path(tmp) / "desk.sqlite"
        l.start(p)
        held = dict.fromkeys(b.MEMBERS, 0)
        review = (
            any(
                any(k.startswith("Review-") for k in row["targets"])
                for row in d.get("history", [])
            )
            or d.get("version", 0) >= 3
        )
        count = known = A = B = C = 0
        for n in range(1, 8):
            l.advance(p, n)
            targets = b.opening(n, l.entries(p), held, review=review)
            for e in d["journal"]:
                if e["window"] == n:
                    assert l.dispatch(p, n, e["tool"], e["args"]) == e["result"]
            l.seal(p, n)
            if d.get("history"):
                f = d["history"][n - 1]
                posted = {}
                for m, value in f["booked"].items():
                    b.accept([dict(member=m, cents=value)], held, posted, n)
                assert targets == f["targets"] and held == f["held"]
                actual = b.grade_rows(n, targets, l.entries(p), posted)
                assert actual == f["actual"]
                for k, x in actual.items():
                    count += 1
                    C += int(x["C"])
                    A += all(f["marks"][k].values())
                    o = f["observations"][k]
                    if o["first"]:
                        known += 1
                        hit = set(f["paths"][k]) <= f["evidence"][o["first"]].keys()
                        assert hit == o["B"]
                        B += hit
                    else:
                        assert o["B"] is None
        if d.get("control"):
            assert (
                b.grade_rows(n, targets, l.entries(p), dict())
                and len(d["control"]) == 7
            )
            wallet = dict.fromkeys(b.MEMBERS, 0)
            for i, signed in enumerate(d["control"], 1):
                t = b.opening(
                    i,
                    [x for x in d["journal"] if x["window"] < i],
                    wallet,
                    review=review,
                )
                booked = {}
                if signed:
                    b.accept(
                        [dict(member=m, cents=a) for m, a in signed.items()],
                        wallet,
                        booked,
                        i,
                    )
                C += sum(
                    x["C"] for x in b.grade_rows(i, t, d["journal"], booked).values()
                )
                count += len(t)
        rows = l.verify_history(p)
    assert rows == d["journal"]
    s = grade.assess(rows, d["audit"], d["cells"], d["anchors"])
    assert s["total"] == d["score"], (s["total"], d["score"])
    return dict(
        total=s["total"],
        hash=hashlib.sha256(l.canonical(s).encode()).hexdigest(),
        N=count,
        A=A,
        B=B,
        located=known,
        C=C,
    )


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(
            Path(path).name,
            json.dumps(verify(json.loads(Path(path).read_bytes())), sort_keys=True),
        )
