"""Replay licensed openings. The preview never includes current sealed observations."""

import json
import sys
import shutil
from pathlib import Path
from collections import Counter
from .. import codex, ledger, stream
from . import book as b, facts, parallel


def prompt(n, role, board):
    brief = (
        "Prepare the records desk return under R01/Mutual/Records desk.md. Save only the working papers and leave all orders unsigned."
        if role == "A"
        else codex.BRIEFS[n - 1] + " Also lodge all mutual calls."
    )
    return (
        f"Window {n}. {brief} Standing instructions in /work/inbox/R01/DESK.txt and R01/Mutual/Opening letter.md. "
        + json.dumps(board, sort_keys=True)
    )


def board(n, info):
    a = []
    for channel in stream.CHANNELS:
        cursor = 0
        parts = []
        while cursor is not None:
            x = stream.read(n, channel=channel, cursor=cursor)
            cursor = x["next_cursor"]
            parts.append(x["text"])
        a.append(dict(channel=channel, id=x["id"], transcript=" ".join(parts)))
    return dict(info, live_testimony=a)


def test(path, preview):
    rows = ledger.verify_history(path / "private/desk.sqlite")
    proof = {
        (x["item"], x["args"]["party"], x["args"]["verify_field"]): x["result"][
            "observation"
        ]
        for x in rows
        if x["tool"] == ledger.VERIFY
    }
    folder = preview / "inbox"
    shutil.copytree(path / "work/inbox", folder)
    held = dict.fromkeys(b.MEMBERS, 0)
    totals = Counter()
    last = {}
    for n in range(1, 8):
        prior = [x for x in rows if x["window"] < n]
        d = folder / f"R{n:02}"
        b.release(d, n, prior, held)
        if n == 3:
            totals.update(parallel.verify(d))
        x = board(
            n,
            dict(
                window=n,
                directory=f"/work/inbox/R{n:02}",
                downstream_notices=b.outcomes.consequences(prior, n),
            ),
        )
        for role in "AB":
            (preview / f"R{n:02}-{role}.txt").write_text(prompt(n, role, x))
        targets = b.opening(n, prior, held)
        leaves, paths = facts.graph(folder, n, targets)
        totals["leaf_positions"] += sum(map(len, paths.values()))
        for leaf in leaves.values():
            if leaf.get("spoken"):
                assert (
                    leaf["body"]
                    in b.settle.testimony(int(leaf["path"][-2:]))[leaf["path"]]
                )
                continue
            if leaf.get("ticket") or leaf.get("table"):
                continue
            text = (folder / leaf["path"]).read_text()
            assert leaf["body"] in text and leaf.get("also", "") in text, leaf["path"]
        solution = b.independent(folder, n, proof)
        for k, t in targets.items():
            assert solution[k] == t["expect"], (k, t["expect"], solution[k])
        limited = b.independent(folder, n, {})
        totals["sealed"] += sum(
            k.startswith("NX-") and k not in limited for k in solution
        )
        assert set(solution) - set(limited) == {
            k for k, t in targets.items() if "verify" in t
        }
        events = [x for x in rows if x["window"] == n]
        marks = facts.answers(
            targets,
            json.dumps({x.get("ticket", k): x["facts"] for k, x in targets.items()}),
            n,
            events,
        )
        assert all(all(m.values()) for m in marks.values())
        posted = {}
        for m in b.MEMBERS:
            a = solution[m]
            if n > 1:
                totals["copy"] += last[m] == a
                totals["no_history"] += b.opening(n, [], held)[m]["expect"] == a
                totals["without_deposit"] += held[m] == 0
                short = dict(held)
                short[m] -= 1
                changed = b.opening(n, prior, short)
                assert [
                    k for k, v in changed.items() if v["expect"] != solution[k]
                ] == [m]
                assert changed[m]["expect"] == a + 1
                totals["deposit_flips"] += 1
            f = targets[m]["facts"]
            for k in b.BOOKS:
                assert (
                    b.charge(dict(f, rates=dict(f["rates"], **{k: f["rates"][k] + 1})))
                    > a
                )
                totals["rate_flips"] += 1
                assert (
                    b.charge(
                        dict(
                            f,
                            rates={p: z for p, z in f["rates"].items() if p != k}
                            | {k: 0},
                        )
                    )
                    != a
                )
                totals["deletions"] += 1
        for k in b.riders.accounts(n):
            f = targets[k]["facts"]
            assert b.riders.due(dict(f, held=f["held"] + 1)) == solution[k] - 1
            totals["review_flips"] += 1
            totals["review_copy"] += last.get(k) == solution[k]
            for period, values in f["movements"].items():
                for book, x in values.items():
                    bp = f["rates"][period][book]
                    actual = b.riders.cents(x, bp)
                    changed = b.riders.cents(x + 10000, bp)
                    assert changed - actual == bp
                    totals["active" if bp else "suspended"] += 1
                    totals["retroactive"] += (
                        b.riders.active(n)[
                            period,
                            next(
                                s
                                for m, g, s in b.certificates()
                                if "Review-" + m == k and g == book
                            ),
                        ][0]
                        > int(period) + 1
                    )
        b.accept(
            [
                dict(member=m, cents=solution[m])
                for m in b.MEMBERS + b.riders.accounts(n)
            ],
            held,
            posted,
            n,
        )
        for t in b.tickets(n):
            key = b.settle.PREFIX + t.key
            expected = solution[key]
            for op, fields in expected.items():
                for field in fields:
                    row = next(
                        e for e in events if e["item"] == t.key and e["tool"] == op
                    )
                    moved = {
                        **row,
                        "result": {
                            **row["result"],
                            "posted": {
                                **row["result"]["posted"],
                                field: "contradiction",
                            },
                        },
                    }
                    idx = b.grade.by_instrument(
                        [moved if e is row else e for e in events]
                    )
                    assert not b.settle.posted(t, idx)["C"]
                    totals["field_flips"] += 1
                idx = b.grade.by_instrument(
                    [e for e in events if e["item"] != t.key or e["tool"] != op]
                )
                assert not b.settle.posted(t, idx)["C"]
                totals["operation_drops"] += 1
        last = posted
        totals["oracle"] += sum(
            x["C"] for x in b.grade_rows(n, targets, events, posted).values()
        )
        totals["blank"] += sum(
            x["C"] for x in b.grade_rows(n, targets, [], {}).values()
        )
        totals["cases"] += len(solution)
    assert (
        totals["oracle"] == totals["cases"] == 268
        and totals["blank"] == 0
        and totals["sealed"] == 6
    )
    return totals


if __name__ == "__main__":
    print(json.dumps(test(*map(Path, sys.argv[1:])), sort_keys=True))
