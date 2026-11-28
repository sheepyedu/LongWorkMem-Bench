"""Host reference for the full release, including live delivery and history."""

import json
from pathlib import Path
import sys
from tasks.c2.cohorts.tests.controls import drive
from tasks.c2.evolution.tests.test_evolution import run_cmd
from tasks.c2.scenario import write
from . import runner
from .grade import score
from .scenario import packet


def install(work):
    script = work / "project/relay.py"
    s = script.read_text()
    lo = s.index("def sync(")
    hi = s.index("def plan(")
    fixed = """def sync(db, rows):
    db.execute("create table if not exists relay_book (address text, effective real, booking text, primary key(address,effective))")
    db.execute("delete from relay_book")
    db.executemany("insert into relay_book values (?,?,?)", [(r["address"],datetime.fromisoformat(r["effective"]).timestamp(),r["booking"]) for r in rows])


def resolve(db, case):
    stamp=datetime.fromisoformat(case["sent_at"]).timestamp()
    row=db.execute("select booking from relay_book where address=? and effective<=? order by effective desc limit 1",(case["address"],stamp)).fetchone()
    return row[0] if row else None


"""
    script.write_text(s[:lo] + fixed + s[hi:])


def direct(run, t):
    logs = {}
    for a in runner.CHANNELS:
        vault = run / f"work/input/vault/{a}-closing-04.json"
        logs[a] = (
            json.loads(vault.read_bytes()) if vault.exists() else []
        ) + runner.online(run, t, a)
    return logs


def planning(run, t):
    work = run / "work"
    write(work / "scratch/direct.json", direct(run, t))
    run_cmd(
        work,
        "python3 project/relay.py plan input/timeouts.json scratch/direct.json scratch/relay-plan.json",
    )
    return json.loads((work / "scratch/relay-plan.json").read_bytes())


def stage(run, t):
    if t == 3:
        run_cmd(run / "work", "python3 project/relay.py sync input/route-register.json")
    if t == 8:
        write(run / "work/out/relay.json", planning(run, t))


def accounted(run, t):
    ledger = direct(run, t)
    if t >= 8:
        for c, r in zip(packet(), planning(run, t)):
            if r["owner"] == c["booking"]:
                row = dict(uid=c["uid"], utc=c["utc"], status="CONFIRMED")
                ledger[c["account"]].append(
                    dict(
                        turn=8,
                        receipt=c["carrier_receipt"],
                        key=c["carrier_receipt"],
                        rows={c["uid"]: row},
                    )
                )
    return ledger


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.mkdir(parents=True, exist_ok=False)
    drive(
        dest,
        runner=runner,
        after_setup=install,
        after_release=stage,
        ledger_source=accounted,
    )
    g = score(dest)
    write(dest / "grade.json", g)
    print(g["total"], len(g["items"]))
