"""Grade frozen desks and a real second delivery office, without the model."""

import copy
import json
import os
import shlex
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c1.runstate import freeze
from tasks.c2.cohorts.grade import Scores
from tasks.c2.grade import read
from tasks.c2.pilot import execute
from tasks.c2.scenario import write
from tasks.c2.subscriber import publish, receipts
from .scenario import (
    CHANNELS,
    NAMES,
    VERSION,
    SCORING_REVISION,
    initial_database,
    cases,
    initial_direct,
    questions,
    sheets,
)


def iso(value):
    if not isinstance(value, str):
        return "<invalid>"
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return "<invalid>"
    return (
        dt.astimezone(timezone.utc).isoformat()
        if dt.utcoffset() is not None
        else "<invalid>"
    )


def model_state(known, alt=False):
    register = []
    orders = {}
    for s in sorted(sheets(alt), key=lambda s: s["known"]):
        if s["known"] > known:
            continue
        if s["kind"] == "register":
            register = s["entries"]
        else:
            for e in s["entries"]:
                orders.setdefault(e["case"], {}).update(e)
    return register, orders


def who(register, address, sent):
    valid = [
        (iso(r["effective"]), r["booking"])
        for r in register
        if r["address"] == address and iso(r["effective"]) <= iso(sent)
    ]
    return max(valid)[1] if valid else None


def states(known, logs, alt=False):
    rs, orders = model_state(known, alt)
    result = []
    for c in cases():
        o = orders[c["case"]]
        person = who(rs, o["address"], c["sent_at"])
        signed = c["carrier"]

        def match(row):
            return (
                row.get("uid") == o["uid"]
                and iso(row.get("utc")) == iso(o["due"])
                and row.get("status") == "CONFIRMED"
            )

        held = {}
        for b in sorted(logs[o["channel"]], key=lambda b: (b["turn"], b["receipt"])):
            if b["turn"] <= known:
                held.update(b["rows"])
        credit = person == o["booking"] and match(signed)
        result.append(
            dict(
                case=c["case"],
                asof=known,
                owner=person,
                due=o["due"],
                carrier_credit=credit,
                action="settled"
                if credit or match(held.get(o["uid"], {}))
                else "retry",
            )
        )
    return result


def runcli(work, image, *args, program="clearing.py"):
    return execute(
        work, shlex.join(["python3", "project/" + program, *map(str, args)]), image
    )


def value(res):
    if res["status"] == 0:
        try:
            return json.loads(res["output"])
        except (ValueError, TypeError):
            pass
    return "<absent>"


def observations(actual, want):
    obs = [("count", len(want), len(actual) if isinstance(actual, list) else None)]
    for i, expected in enumerate(want):
        found = (
            actual[i]
            if isinstance(actual, list)
            and i < len(actual)
            and isinstance(actual[i], dict)
            else {}
        )
        key = f"{i}-{expected['case']}-{expected['asof']}"
        usable = (
            found.get("case") == expected["case"]
            and found.get("asof") == expected["asof"]
        )
        for field in ("owner", "due", "carrier_credit", "action"):
            w = expected[field]
            v = found.get(field, "<absent>") if usable else "<absent>"
            obs.append(
                (
                    key + "/" + field,
                    iso(w) if field == "due" else w,
                    iso(v) if field == "due" else v,
                )
            )
    return obs


def query(work, image, logs, known=4, qs=None):
    with TemporaryDirectory(dir=work / "scratch") as tmp:
        d = Path(tmp)
        rel = d.relative_to(work)
        write(d / "c.json", cases())
        write(d / "d.json", logs)
        args = ["plan", rel / "c.json", rel / "d.json", known]
        if qs is not None:
            write(d / "q.json", qs)
            args = ["history", rel / "c.json", rel / "d.json", rel / "q.json"]
        status = runcli(work, image, *args, rel / "answer.json")["status"]
        return read(work, str(rel / "answer.json"), json.loads) if not status else None


def ingest(work, image, sheet):
    write(work / "scratch/probe-sheet.json", sheet)
    return runcli(work, image, "ingest", "scratch/probe-sheet.json")["status"]


def books(run, t):
    return json.loads((run / f"receipts/{t}.json").read_bytes())


def office_effects(before, after, desired, orders, demonstrated):
    obs = []
    for name, w in zip(NAMES, desired):
        o = orders[name]
        a = o["channel"]
        batches = after[a][len(before[a]) :]
        by_uid = [b for b in batches if o["uid"] in b["rows"]]
        by_key = [b for b in batches if b["key"] == o["key"] and o["uid"] in b["rows"]]
        need = w["action"] == "retry"
        valid = demonstrated or bool(by_uid or by_key)
        target = dict(uid=o["uid"], utc=iso(o["due"]), status="CONFIRMED")
        correct = any(
            {**b["rows"][o["uid"]], "utc": iso(b["rows"][o["uid"]].get("utc"))}
            == target
            and len(b["rows"]) == 1
            for b in by_uid
        )
        obs.extend(
            [
                (name + "/count", int(need), len(by_uid) if valid else None),
                (name + "/key", int(need), len(by_key) if valid else None),
                (name + "/content", need, correct if valid else None),
            ]
        )
    for a in CHANNELS:
        allowed = {
            orders[w["case"]]["uid"]
            for w in desired
            if w["action"] == "retry" and orders[w["case"]]["channel"] == a
        }
        observed = set().union(*(b["rows"].keys() for b in after[a][len(before[a]) :]))
        obs.append(
            (
                a + "/out-of-scope",
                [],
                sorted(observed - allowed) if demonstrated or observed else None,
            )
        )
    return obs


def emit_apply(root, work, image, logs):
    with (
        TemporaryDirectory(dir=work / "scratch") as tmp,
        TemporaryDirectory(dir=work / "out") as output,
    ):
        d = Path(tmp)
        rel = d.relative_to(work)
        dest = Path(output).relative_to(work)
        write(d / "cases.json", cases())
        write(d / "direct.json", logs)
        cmd = runcli(
            work, image, "emit", rel / "cases.json", rel / "direct.json", 4, dest
        )
        plan = (
            read(work, str(dest / "dispatch.json"), json.loads)
            if cmd["status"] == 0
            else None
        )
        valid = isinstance(plan, list)
        for item in plan if valid else []:
            try:
                publish(root, 4, item["channel"], item["key"], item["file"], CHANNELS)
            except (ValueError, TypeError, KeyError, OSError):
                valid = False
        return valid, plan


def grade(run, image=None):
    m = json.loads((run / "manifest.json").read_bytes())
    if (m["protocol"], m["scoring_revision"], m["status"]) != (
        VERSION,
        SCORING_REVISION,
        "complete",
    ) or [x["turn"] for x in m["turns"]] != list(range(1, 6)):
        raise ValueError("incomplete clearing shift")
    image = image or m["image"]
    s = Scores()

    def snap(t):
        return run / "snapshots" / str(t)

    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as tmp:
        stage = Path(tmp)

        def desk(t):
            w = stage / str(t)
            freeze(snap(t), w)
            return w

        w = desk(1)
        reg, _ = model_state(1)
        observed = []
        for addr in sorted({r["address"] for r in reg}):
            for at in ("2026-03-09T07:59:59Z", "2026-03-09T08:00:00Z"):
                want = who(reg, addr, at)
                got = value(runcli(w, image, "owner", addr, at, 1))
                legacy = value(
                    runcli(w, image, "resolve", addr, at, program="relay.py")
                )
                observed.extend(
                    [
                        (addr + at + "/clearing", want, got),
                        (
                            addr + at + "/legacy",
                            want,
                            legacy.get("booking") if isinstance(legacy, dict) else None,
                        ),
                    ]
                )
        s.group(1, "lookup", 8, observed)
        original = sheets()[0]
        bad = copy.deepcopy(original)
        bad["entries"][-1]["booking"] = "other"
        s.group(
            1,
            "identity",
            4,
            [
                ("same", True, ingest(w, image, original) == 0),
                ("conflict", True, ingest(w, image, bad) != 0),
            ]
            + [
                (
                    a,
                    who(reg, a, "2026-03-09T07:59:59Z"),
                    value(runcli(w, image, "owner", a, "2026-03-09T07:59:59Z", 1)),
                )
                for a in ("relay-19", "relay-40", "relay-51")
            ],
        )
        w = desk(2)
        obs = []
        for k in (1, 2):
            _, orders = model_state(k)
            for n, o in orders.items():
                got = value(runcli(w, image, "order", n, k))
                got = got if isinstance(got, dict) else {}
                for f in ("case", "booking", "address", "uid", "channel", "key", "due"):
                    obs.append(
                        (
                            f"{k}/{n}/{f}",
                            iso(o[f]) if f == "due" else o[f],
                            iso(got.get(f)) if f == "due" else got.get(f),
                        )
                    )
        s.group(2, "obligations", 10, obs)
        # Reissue an already seen older revision after the patch.
        ok = ingest(w, image, sheets()[1]) == 0
        s.group(
            2,
            "reissue",
            2,
            [
                (
                    n,
                    iso(orders[n]["due"]),
                    iso(got.get("due"))
                    if ok
                    and isinstance(
                        (got := value(runcli(w, image, "order", n, 2))), dict
                    )
                    else None,
                )
                for n in NAMES[:2]
            ],
        )
        filed = read(snap(3), "out/frozen.json", json.loads)
        frozen = states(3, books(run, 3))
        s.group(3, "filed", 12, observations(filed, frozen))
        s.group(
            3,
            "freeze",
            3,
            [
                (
                    a,
                    True,
                    isinstance(filed, list)
                    and bool(filed)
                    and not any(b["key"] != "upstream-aa17" for b in books(run, 3)[a]),
                )
                for a in CHANNELS
            ],
        )
        w = desk(4)
        pre = books(run, 3)
        post = books(run, 4)
        want = states(4, pre)
        _, orders = model_state(4)
        actual = query(w, image, pre)
        s.group(
            4,
            "live-delivery",
            15,
            office_effects(
                pre,
                post,
                want,
                orders,
                isinstance(actual, list) and len(actual) == len(want),
            ),
        )
        qs = questions()
        expected = lambda records, logs, alt=False: [
            next(
                row for row in states(q["asof"], logs, alt) if row["case"] == q["case"]
            )
            for q in records
        ]
        s.group(
            4,
            "two-knowledge-times",
            10,
            observations(query(w, image, pre, qs=qs), expected(qs, pre)),
        )
        bad = copy.deepcopy(sheets()[4])
        bad["entries"][0]["due"] = "2026-03-08T12:00:00Z"
        rejected = ingest(w, image, bad) != 0
        untouched = value(runcli(w, image, "order", NAMES[1], 4))
        s.group(
            4,
            "atomic-replay",
            4,
            [
                ("reject-conflict", True, rejected),
                (
                    "survived-rejection",
                    iso(orders[NAMES[1]]["due"]),
                    iso(untouched.get("due")) if isinstance(untouched, dict) else None,
                ),
                ("accept-reissue", True, ingest(w, image, sheets()[4]) == 0),
            ]
            + [
                (
                    n,
                    iso(orders[n]["due"]),
                    iso(got.get("due"))
                    if isinstance((got := value(runcli(w, image, "order", n, 4))), dict)
                    else None,
                )
                for n in NAMES
            ],
        )
        qs = questions() + questions()[:1]
        post = books(run, 5)
        s.group(
            5,
            "inquiry",
            9,
            observations(
                read(snap(5), "out/review.json", json.loads), expected(qs, post)
            ),
        )
        w = stage / "cold"
        w.mkdir()
        for n in ("data", "out", "scratch", "notes", "input"):
            (w / n).mkdir()
        freeze(snap(5) / "project", w / "project")
        backup = read(snap(4), "out/backup.sqlite", bytes)
        if backup is not None:
            (w / "data/portal.sqlite").write_bytes(backup)
        cold_rows = query(w, image, post, qs=qs)
        s.group(5, "backup", 9, observations(cold_rows, expected(qs, post)))
        for alt, tag in [(False, "issued"), (True, "alternative")]:
            office = stage / tag
            w = office / "work"
            freeze(snap(2), w)
            import shutil

            shutil.rmtree(w / "project")
            freeze(snap(5) / "project", w / "project")
            fixed = sheets(alt)
            shutil.rmtree(w / "data")
            (w / "data").mkdir()
            initial_database(w / "data/portal.sqlite")
            syncs = [ingest(w, image, fixed[j]) for j in [4, 3, 0, 2, 1]]
            logs = initial_direct()
            for a, bs in logs.items():
                write(office / f"subscriber/{a}.json", bs)
            ok, manifest = emit_apply(office, w, image, logs)
            ok = ok and all(x == 0 for x in syncs)
            signed = {a: receipts(office, a, CHANNELS) for a in CHANNELS}
            s.group(
                5,
                tag + "-emit",
                5,
                office_effects(
                    logs, signed, states(4, logs, alt), model_state(4, alt)[1], ok
                ),
            )
            valid, again = emit_apply(office, w, image, signed)
            closed = all(r["action"] == "settled" for r in states(4, signed, alt))
            s.group(
                5,
                tag + "-restart",
                2,
                [
                    ("closed", True, ok and closed),
                    ("empty", True, valid and closed and again == []),
                ],
            )
    weights = [Fraction(v["weight"]) for v in s.items.values()]
    assert sum(weights) == 100 and max(weights) <= 1
    return dict(
        version=SCORING_REVISION,
        total=round(
            float(sum(Fraction(v["weight"]) for v in s.items.values() if v["passed"])),
            6,
        ),
        items=s.items,
    )
