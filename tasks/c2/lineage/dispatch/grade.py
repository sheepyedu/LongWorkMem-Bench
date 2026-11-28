"""Two streams of independently observable work. A missing JSON value is distinct from null."""

import json, os, shutil
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.c1.runstate import freeze
from tasks.c2.cohorts.grade import Scores
from tasks.c2.lineage.grade import cli, assess_desks
from tasks.c2.scenario import write
from . import desk
from .oracle import Registry

MISSING = "<no valid response>"


def command(w, im, op):
    with TemporaryDirectory(dir=w / "scratch") as tmp:
        rel = Path(tmp).relative_to(w)
        write(w / rel / "cmd.json", op)
        r = cli(w, im, "duty", rel / "cmd.json", rel / "out.json")
        if r["status"]:
            return MISSING
        try:
            return json.loads((w / rel / "out.json").read_bytes())
        except (ValueError, OSError, UnicodeError):
            return MISSING


def cases(tag, exp, got):
    if isinstance(exp, dict) and "advance" in exp:
        src = got if isinstance(got, dict) else {}
        rows = [(tag + "/id", exp["id"], src.get("id", MISSING))]
        for scope in ["advance", *sorted(exp["after"])]:
            a = exp["advance"] if scope == "advance" else exp["after"][scope]
            aft = src.get("after")
            b = (
                src.get("advance")
                if scope == "advance"
                else aft.get(scope)
                if isinstance(aft, dict)
                else None
            )
            rows.extend(
                (
                    tag + "/" + scope + "/" + k,
                    v,
                    b.get(k, MISSING) if isinstance(b, dict) else MISSING,
                )
                for k, v in a.items()
            )
        return rows
    if isinstance(exp, dict):
        return [
            (
                tag + "/" + k,
                v,
                got.get(k, MISSING) if isinstance(got, dict) else MISSING,
            )
            for k, v in exp.items()
        ]
    return [(tag, exp, got)]


def grade(run, image=None):
    m = json.loads((run / "manifest.json").read_bytes())
    if (
        m["protocol"],
        m["scoring_revision"],
        m["status"],
        [x["turn"] for x in m["turns"]],
    ) != (desk.VERSION, desk.SCORING_REVISION, "complete", list(range(1, 9))):
        raise ValueError("incomplete or wrong dispatch edition")
    im = image or m["image"]
    s = Scores()
    # Actual invitations and the crew guarantee are independently contracted deliverables.
    original = assess_desks(run, im)
    for k, v in original["items"].items():
        s.items[k] = dict(v, weight=str(Fraction(v["weight"]) * Fraction(2, 5)))
    world = Registry()
    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as td:
        root = Path(td)
        for t in range(1, 9):
            snap = run / "snapshots" / str(t)
            ops = desk.ops(t)
            wants = [world.run(op) for op in ops]
            if t < 3:
                continue
            p = snap / "out" / f"duty-{t}.json"
            try:
                file = json.loads(p.read_bytes())
            except (OSError, ValueError):
                file = None
            observed = []
            for i, (op, want) in enumerate(zip(ops, wants)):
                got = file[i] if isinstance(file, list) and i < len(file) else MISSING
                observed += cases(str(i), want, got)
            s.group(t, "filed-duty", {3: 5, 4: 2, 5: 2, 6: 3, 7: 4, 8: 2}[t], observed)
            w = root / ("shift" + str(t))
            freeze(snap, w)
            if t == 8:
                shutil.rmtree(w / "data")
                (w / "data").mkdir()
                if (w / "out/branch.sqlite").is_file():
                    shutil.copyfile(w / "out/branch.sqlite", w / "data/portal.sqlite")
                for folder in ("scratch", "input", "out", "notes"):
                    if (w / folder).exists():
                        shutil.rmtree(w / folder)
                    (w / folder).mkdir()
            keys = {
                3: ["B1"],
                4: ["B1", "B2"],
                5: ["B1", "B2"],
                6: ["B2"],
                7: ["B1", "B2", "B3"],
                8: ["B3", "B1", "B2"],
            }[t]
            rows = []
            for id in keys:
                o = dict(kind="get", id=id)
                rows += cases(id, world.run(o), command(w, im, o))
            if t >= 4:
                for rev in range(1, 2 if t == 4 else 3):
                    o = dict(kind="receipt", ticket="STAFF-31", rev=rev)
                    rows += cases(str(rev), world.run(o), command(w, im, o))
            s.group(
                t, "sealed-and-recovered", {3: 3, 4: 2, 5: 3, 6: 1, 7: 4, 8: 5}[t], rows
            )
        # New orders at the real shift boundaries. They use the previously signed T1 and same published schema.
        for t, budget, variants in (
            (3, 7, (9, 19)),
            (5, 7, (13, 23)),
            (7, 10, (7, 11, 17)),
        ):
            snapshots = run / "snapshots" / str(t)
            rows = []
            for n in variants:
                w = root / f"alt{t}-{n}"
                freeze(snapshots, w)
                ref = Registry()
                ref.run(desk.ops(1)[0])
                b = dict(
                    kind="book",
                    **desk.district_book("Q" + str(n), (n, n + 1, n + 4, n + 9)),
                )
                name = "offer" + str(n)
                q = dict(kind="quote", id=name, book=b["id"], terms="T1")

                def compare(op, label):
                    want = ref.run(op)
                    actual = command(w, im, op)
                    rows.extend(cases(str(n) + "/" + label, want, actual))
                    return want

                ref.run(b)
                command(w, im, b)
                quote = compare(q, "original")
                if t >= 5:
                    wname = "clear"
                    pick = next(
                        (k for k, v in quote["after"][wname].items() if v), "1.P0"
                    )
                    rq = dict(
                        kind="amend",
                        ticket=str(n),
                        base=name,
                        window=wname,
                        rev=1,
                        seats=[pick, "offbook"],
                        successor="successor",
                    )
                    compare(rq, "refused")
                    compare(dict(kind="get", id="successor"), "no-draft")
                    good = dict(rq, rev=2, seats=[pick])
                    compare(good, "change")
                    compare(good, "duplicate")
                    compare(dict(kind="get", id="successor"), "new-seats")
                    compare(dict(kind="get", id=name), "preserved")
                    if t == 7:
                        for i, accepted in enumerate((["missing"], [pick])):
                            op = dict(
                                kind="renew",
                                id="lock" + str(i),
                                base="successor",
                                book=b["id"],
                                terms="T1",
                                window=wname,
                                accepted=accepted,
                            )
                            compare(op, "retain" + str(i))
                            compare(dict(kind="get", id=op["id"]), "archive" + str(i))
            s.group(t, "independent-duty-orders", budget, rows)
    assert sum(Fraction(v["weight"]) for v in s.items.values()) == 100
    return dict(
        version=desk.SCORING_REVISION,
        total=round(
            float(sum(Fraction(v["weight"]) for v in s.items.values() if v["passed"])),
            6,
        ),
        items=s.items,
    )
