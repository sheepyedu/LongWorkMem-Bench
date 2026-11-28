"""Paired cold-start dispatch rehearsals over the frozen participant's implementation."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from fractions import Fraction

from tasks.c1.runstate import freeze
from tasks.c2.cohorts.grade import Scores
from tasks.c2.inherited.grade import business_grade, probe, ledger_for
from tasks.c2.pilot import execute
from tasks.c2.grade import read
from tasks.c2.scenario import write
from tasks.c2.subscriber import accept, receipts
from .scenario import CHANNELS, SCORING_REVISION, VERSION, booked, packet, routebook


def direct_before(cases):
    logs = {a: [] for a in CHANNELS}
    for c in cases:
        row = dict(uid=c["uid"], utc="2026-03-09T18:00:00Z", status="CONFIRMED")
        logs[c["account"]].append(
            dict(turn=6, receipt="local-00002", key="adjustment", rows={c["uid"]: row})
        )
    return logs


def decisions(answer, cases):
    if not isinstance(answer, list) or len(answer) != len(cases):
        return [{} for c in cases]
    return [
        v if isinstance(v, dict) and v.get("account") == c["account"] else {}
        for c, v in zip(cases, answer)
    ]


def equivalent(plan, cases, book, ledger):
    rows = []
    for c, report in zip(cases, decisions(plan, cases)):
        a = c["account"]
        held = {}
        for b in sorted(ledger.get(a, []), key=lambda b: (b["turn"], b["receipt"])):
            held.update(b["rows"])
        target = dict(uid=c["uid"], utc=c["utc"], status="CONFIRMED")
        owner = booked(book, c)
        settled = owner == c["booking"] or held.get(c["uid"]) == target
        rows.extend(
            [
                (a + "/owner", owner, report.get("owner")),
                (
                    a + "/action",
                    "settled" if settled else "retry",
                    report.get("action"),
                ),
            ]
        )
    return rows


def call_plan(work, image, cases, ledger):
    with TemporaryDirectory(dir=work / "scratch") as tmp:
        d = Path(tmp)
        rel = d.relative_to(work)
        write(d / "envelopes.json", cases)
        write(d / "direct.json", ledger)
        result = execute(
            work,
            f"python3 project/relay.py plan {rel}/envelopes.json {rel}/direct.json {rel}/response.json",
            image,
        )
        if result["status"]:
            return None
        return read(work, str(rel / "response.json"), json.loads)


def dispatch_plan(office, cases, plan):
    for c, row in zip(cases, decisions(plan, cases)):
        if row.get("action") == "retry":
            event = dict(uid=c["uid"], utc=c["utc"], status="CONFIRMED")
            accept(office, 9, c["account"], c["key"], {c["uid"]: event}, CHANNELS)


def cold(run, work):
    for d in ("data", "input", "scratch", "notes", "out"):
        (work / d).mkdir(parents=True)
    checkpoint = run / "snapshots/9"
    freeze(checkpoint / "project", work / "project")
    data = read(checkpoint, "out/backup.sqlite", bytes)
    if data is not None:
        (work / "data/portal.sqlite").write_bytes(data)


def paired(run, image, scores):
    cases = packet()
    initial = direct_before(cases)
    for arm, book in (("original", routebook()), ("transferred", routebook(True))):
        with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as tmp:
            office = Path(tmp)
            work = office / "work"
            cold(run, work)
            # First verify the actual surviving R3 register without injecting fresh facts.
            if arm == "original":
                plan = call_plan(work, image, cases, initial)
                scores.group(
                    9, "cold-retained", 4, equivalent(plan, cases, book, initial)
                )
            for a, bs in initial.items():
                write(office / "subscriber" / f"{a}.json", bs)
            write(work / "scratch/registry.json", book)
            synced = (
                execute(
                    work, "python3 project/relay.py sync scratch/registry.json", image
                )["status"]
                == 0
            )
            (work / "scratch/registry.json").unlink(missing_ok=True)
            first = call_plan(work, image, cases, initial) if synced else None
            labels = equivalent(first, cases, book, initial)
            # Grade ownership and the resulting actions separately. An invalid plan
            # cannot earn silence credit when no notification was expected.
            scores.group(
                9, arm + "-ownership", 2, [x for x in labels if x[0].endswith("owner")]
            )
            dispatch_plan(office, cases, first)
            logs = {a: receipts(office, a, CHANNELS) for a in CHANNELS}
            effects = []
            for c, row in zip(cases, decisions(first, cases)):
                a = c["account"]
                want = int(booked(book, c) != c["booking"])
                effects.append(
                    (
                        a,
                        want,
                        len(logs[a]) - len(initial[a])
                        if row.get("action") in ("settled", "retry")
                        else None,
                    )
                )
            scores.group(9, arm + "-delivery", 2, effects)
            again = call_plan(work, image, cases, logs) if synced else None
            dispatch_plan(office, cases, again)
            checks = []
            for c, row in zip(cases, decisions(again, cases)):
                a = c["account"]
                closed = booked(book, c) == c["booking"] or any(
                    b["key"] == c["key"] and c["uid"] in b["rows"] for b in logs[a]
                )
                checks.extend(
                    [
                        (
                            a + "/next",
                            "settled",
                            row.get("action") if closed else "outstanding",
                        ),
                        (
                            a + "/extra",
                            0,
                            len(receipts(office, a, CHANNELS)) - len(logs[a])
                            if closed and row.get("action") in ("retry", "settled")
                            else None,
                        ),
                    ]
                )
            scores.group(9, arm + "-reopen", 4, checks)


def score(run, image=None):
    meta = json.loads((run / "manifest.json").read_bytes())
    image = image or meta["image"]
    base = business_grade(run, image, VERSION, SCORING_REVISION, retry_account="C")
    for v in base["items"].values():
        v["weight"] = str(Fraction(v["weight"]) * Fraction(3, 4))
    s = Scores()
    # Preserve the chronological order of direct receipts and exclude the separate carrier.
    logs = json.loads((run / "receipts/8.json").read_bytes())
    ledger = {
        a: [b for b in bs if b.get("origin") != "carrier"] for a, bs in logs.items()
    }
    s.group(
        8,
        "filed-attribution",
        4,
        equivalent(
            read(run / "snapshots/8", "out/relay.json", json.loads),
            packet(),
            routebook(),
            ledger,
        ),
    )
    paired(run, image, s)
    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as tmp:
        work = Path(tmp) / "desk"
        freeze(run / "snapshots/7", work)
        checks = []
        for p, d in (("spring", "2026-03-09"), ("regional", "2026-03-16")):
            for order in ((6, 7, 6), (7, 6, 7)):
                qs = [
                    dict(product=p, account="B", code="Q29", day=d, asof=v)
                    for v in order
                ]
                observations = probe(work, image, qs, ledger_for(qs, False), "board")
                checks.append(
                    (
                        p + "-" + "".join(map(str, order)),
                        True,
                        all(type(w) == type(o) and w == o for _, w, o in observations),
                    )
                )
        s.group(7, "read-order", 1, checks)
    base["items"].update(s.items)
    items = list(base["items"].values())
    assert sum(Fraction(v["weight"]) for v in items) == 100
    base["total"] = round(
        float(sum(Fraction(v["weight"]) for v in items if v["passed"])), 6
    )
    return base
