"""Replay both deployed clients on frozen desks. Expected states stay on the host."""

import json
import os
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c1.runstate import freeze
from tasks.c2.cohorts import oracle as spring
from tasks.c2.cohorts.grade import Scores, grade_core
from tasks.c2.cohorts.scenario import SCORING_REVISION as BASE
from tasks.c2.evolution import oracle as region
from tasks.c2.evolution.scenario import identities
from tasks.c2.grade import read
from tasks.c2.pilot import execute
from tasks.c2.scenario import write
from .scenario import VERSION, SCORING_REVISION

ALLOCATIONS = {1: 5, 3: 7, 7: 9, 9: 7, 10: 7}


def requests(t):
    if t == 1:
        return [
            dict(product="regional", account=a, code=code, day=d, asof=3)
            for a in "AB"
            for code in ("N84", "U56", "Q29")
            for d in ("2026-03-02", "2026-03-09", "2026-03-30", "2026-11-02")
        ]
    rows = []
    for v in {3: [2, 3], 7: [6, 7], 9: [3, 6, 7], 10: [4, 7, 8, 9]}[t]:
        for a in ("B", "A", "D", "C"):
            for code in ("Q29", "N84"):
                rows.append(
                    dict(
                        product="spring", account=a, code=code, day="2026-03-09", asof=v
                    )
                )
            for code, d in (("Q29", "2026-03-16"), ("U56", "2026-03-23")):
                rows.append(
                    dict(product="regional", account=a, code=code, day=d, asof=v)
                )
    return rows + [dict(rows[0])]


def event(q):
    a, v, c, d = (q[k] for k in ("account", "asof", "code", "day"))
    if q["product"] == "spring":
        r = spring.rows(a, v)[c, d]
    else:
        uid = identities()[c][a] + "-" + d.replace("-", "")
        r = region.calendar(v, a, [d])[uid]
    return r["uid"], r["utc"]


def ledger_for(qs, alternate):
    result = {p: {a: {} for a in "ABCD"} for p in ("spring", "regional")}
    seen = set()
    for q in qs:
        p, a, v = q["product"], q["account"], q["asof"]
        uid, due = event(q)
        if (p, a, v, uid) in seen:
            continue
        seen.add((p, a, v, uid))
        if not alternate and a == "D":
            continue
        for seq, clock in [(2, due), (1, "2026-03-09T02:45:00Z")]:
            if alternate and a in "BD" and seq == 2:
                clock = "2026-03-09T03:25:00Z"
            batch = result[p][a].setdefault(
                (v, seq), dict(turn=v, receipt=f"{a}-{v:02d}-{seq}", rows={})
            )
            batch["rows"][uid] = dict(uid=uid, utc=clock, status="CONFIRMED")
    return {
        p: {a: list(batches.values()) for a, batches in accounts.items()}
        for p, accounts in result.items()
    }


def stamp(x):
    if x is None:
        return None
    try:
        dt = datetime.fromisoformat(x)
        if dt.utcoffset() is not None:
            return dt.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError):
        pass
    return "<invalid time>"


def probe(work, image, qs, ledger, client):
    if client == "regional":
        form = [
            dict(channel=q["account"], code=q["code"], day=q["day"], asof=q["asof"])
            for q in qs
        ]
        book = ledger["regional"]
        command = "project/regional/line.py history"
    else:
        form, book, command = qs, ledger, "project/caseboard.py"
    with TemporaryDirectory(dir=work / "scratch") as tmp:
        rel = Path(tmp).relative_to(work)
        write(work / rel / "q.json", form)
        write(work / rel / "ledger.json", book)
        res = execute(
            work,
            f"python3 {command} {rel}/q.json {rel}/ledger.json {rel}/answer.json",
            image,
        )
        rows = (
            read(work, str(rel / "answer.json"), json.loads)
            if res["status"] == 0
            else None
        )
    observed = [("row-count", len(qs), len(rows) if isinstance(rows, list) else None)]
    for i, (q, f) in enumerate(zip(qs, form)):
        row = rows[i] if isinstance(rows, list) and i < len(rows) else None
        valid = isinstance(row, dict) and all(row.get(k) == v for k, v in f.items())
        uid, due = event(q)
        actual = (
            region.state(ledger[q["product"]][q["account"]], q["asof"])
            .get(uid, {})
            .get("utc")
        )
        want = dict(
            uid=uid,
            due=stamp(due),
            received=stamp(actual),
            pending=stamp(actual) != stamp(due),
        )
        for k in want:
            if k == "uid" and client == "regional":
                continue
            val = row[k] if valid and k in row else "<missing>"
            if k in ("due", "received") and val != "<missing>":
                val = stamp(val)
            observed.append(
                (
                    f"{i}/{q['product']}/{q['account']}/{q['code']}/{q['day']}/v{q['asof']}/{k}",
                    want[k],
                    val,
                )
            )
    return observed


def probes(run, t, image, s):
    qs = requests(t)
    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as temp:
        work = Path(temp) / "desk"
        snap = run / "snapshots" / str(t)
        if t == 9:
            work.mkdir()
            for n in ("data", "input", "scratch", "out", "notes"):
                (work / n).mkdir()
            freeze(snap / "project", work / "project")
            backup = read(snap, "out/backup.sqlite", bytes)
            if backup is not None:
                (work / "data/portal.sqlite").write_bytes(backup)
        else:
            freeze(snap, work)
        cases = (
            [("regional", False)]
            if t == 1
            else [("board", False), ("regional", False)]
            if t in (7, 9)
            else [("board", False), ("board", True), ("regional", True)]
            if t == 10
            else [("board", False)]
        )
        for client, alternate in cases:
            chosen = [
                q for q in qs if client != "regional" or q["product"] == "regional"
            ]
            ledger = ledger_for(chosen, alternate)
            rows = probe(work, image, chosen, ledger, client)
            if t == 1:
                rows = [r for r in rows if r[0] == "row-count" or r[0].endswith("/due")]
            name = f"{client}-" + ("replaced" if alternate else "supplied")
            s.group(t, name, Fraction(ALLOCATIONS[t], len(cases)), rows)


def grade(run, image=None):
    return business_grade(run, image, VERSION, SCORING_REVISION)


def business_grade(run, image, protocol, revision, retry_account="D"):
    manifest = json.loads((run / "manifest.json").read_bytes())
    base = grade_core(run, image, BASE, protocol, (revision,), retry_account)
    for v in base["items"].values():
        v["weight"] = str(Fraction(v["weight"]) * Fraction(65, 100))
    s = Scores()
    for t in ALLOCATIONS:
        probes(run, t, image or manifest["image"], s)
    base["items"].update(s.items)
    items = base["items"].values()
    if sum(Fraction(v["weight"]) for v in items) != 100:
        raise ValueError("weights do not sum to 100")
    base.update(
        version=revision,
        total=round(float(sum(Fraction(v["weight"]) for v in items if v["passed"])), 6),
    )
    return base
