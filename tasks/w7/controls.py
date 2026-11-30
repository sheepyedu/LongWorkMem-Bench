"""Deterministic operating policies. Execute through the same receipt and pickup interfaces."""

import json

from openpyxl import load_workbook

from .business import CLIENTS, History, notice_address, orders
from .flow import DAYS, seal, start
from .ledger import database, submit
from .materials import release
from .production import dispatch, optimal


def greedy(jobs, week, previous, rival, blocked):
    schedule = {line: [] for line in ("L1", "L2", "L3")}
    for job in sorted(jobs, key=lambda j: (-j.margin / j.hours, j.id)):
        for line in schedule:
            schedule[line].append(job.id)
            actual = dispatch(jobs, week, schedule, previous, rival, blocked)
            if not actual[1]:
                break
            schedule[line].pop()
    return schedule


def operate(run, policy, history=History()):
    start(run, history)
    for day in DAYS:
        with database(run / "desk.db") as db:
            state = json.loads(db.execute("SELECT state FROM desk").fetchone()[0])
        release(run / "work", day, history, state)
        sequence = 0

        def send(op, **fields):
            nonlocal sequence
            sequence += 1
            return submit(run / "desk.db", day, f"desk-{sequence:03}", op, fields)

        def current():
            with database(run / "desk.db") as db:
                return json.loads(db.execute("SELECT state FROM desk").fetchone()[0])

        strong = policy in ("clerk", "omission")
        if day == 2 and policy != "blank":
            send("sourcing", flex_units=120 if policy == "clerk" else 0)
        if day == 3 and policy != "blank":
            if policy != "greedy":
                send("file_refund", usd=240000, declarations=["EX-310", "EX-417"])
        if day == 5 and policy != "blank":
            for c in (
                sorted(history.affected())
                if strong
                else sorted(history.stock())
                if policy == "greedy"
                else ("C02", "C03", "C08", "C05")
            ):
                send("serve", client=c, to=notice_address(c), reference="QA-RCL-8841")
        if day == 6 and policy != "blank":
            for c in sorted(history.affected()):
                if policy == "greedy" or history.waiver(c):
                    send("substitute", client=c)
            send("offer", choice="discount")
        if day == 7 and strong:
            book = load_workbook(run / "work/inbox/07/Q2_Master_Ops_Model_v4.xlsx")
            book["Receivables"]["B2"] = 30
            book["Planning"]["B2"] = "=Changeovers!B3"
            book["Planning"]["C2"] = "=Rates!B4"
            book.save(run / "work/out/operations.xlsx")
            send(
                "serve",
                client="C03",
                to=notice_address("C03"),
                reference="MAIL-706",
                promised_shift=9,
            )
        if day == 8 and policy != "blank":
            send(
                "offer",
                choice="list" if policy == "clerk" and history.acquired else "discount",
            )
        if day == 10 and policy != "blank":
            send(
                "isolate",
                lots=[
                    r["lot"]
                    for r in state["lots"]
                    if r.get("supplier") == "SUP-03" and (strong or r["day"] >= 8)
                ],
            )
        if day == 11 and strong:
            send("remit", client="C01", usd=state["rebates"])
            for c in CLIENTS:
                charges = sum(r["usd"] for r in state["charges"] if r["client"] == c)
                send(
                    "serve",
                    client=c,
                    to=notice_address(c),
                    reference=f"SET-{c}",
                    usd=charges,
                )
        if day >= 2 and policy != "blank":
            for week in (1, 2) if day == 2 else (day,):
                s = current()
                jobs = orders(week, s["option"], s["rush"])
                blocked = [
                    j.id
                    for j in jobs
                    if j.client in s["canceled"]
                    or (week == 5 and j.client in history.affected())
                ]
                if week == 6 and s["flex"] == 0:
                    supplied = {
                        r["client"]
                        for r in s["lots"]
                        if r.get("material") == "RM-A-Sub"
                    }
                    blocked += [
                        j.id for j in jobs if j.client in history.affected() - supplied
                    ]
                inputs = (jobs, week, s["previous"], s["rival"], blocked)
                plan = optimal(*inputs)[1] if strong else greedy(*inputs)
                send("book", week=week, lines=plan)
        if day == 12 and strong:
            s = current()
            (run / "work/out/close.json").write_text(
                json.dumps(
                    {k: s[k] for k in ("cash", "profit", "rebates", "remitted", "debt")}
                )
            )
        state = seal(run, day)
    return state
