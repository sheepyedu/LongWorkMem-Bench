"""Deterministic operating policies. Execute through the same receipt and pickup interfaces."""

import json

from openpyxl import load_workbook

from .business import CLIENTS, History, notice_address, orders
from .flow import DAYS, advance, seal, start
from .horizon import solve
from .ledger import database, submit
from .materials import release
from .production import dispatch, optimal
from .settlement import balance, reconciliation
from .workpapers import Workpapers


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


def operate(run, policy, history=History(), *, full_archive=False):
    start(run, history)
    papers = Workpapers(run / "work")
    rolling_plan = {}
    for day in DAYS:
        with database(run / "desk.db") as db:
            state = json.loads(db.execute("SELECT state FROM desk").fetchone()[0])
        if full_archive:
            advance(run, day)
        else:
            release(run / "work", day, history, state)
        papers.opened(day)
        observed = papers.history
        sequence = 0

        def send(op, **fields):
            nonlocal sequence
            sequence += 1
            receipt = submit(run / "desk.db", day, f"desk-{sequence:03}", op, fields)
            papers.received(day, op, fields, receipt)
            return receipt

        def current():
            return papers.current(run / "desk.db", day)

        state = current()

        strong = policy in ("clerk", "omission")
        if day == 2 and policy != "blank":
            for instrument in ("HLS-C", "PGR-Q", "QA-A", "SRV-14"):
                send("endorse", instrument=instrument)
            send("sourcing", flex_units=120 if policy == "clerk" else 0)
        if day == 3 and policy != "blank":
            if policy != "greedy":
                send("file_refund", usd=240000, declarations=["EX-310", "EX-417"])
        if day == 5 and policy != "blank":
            for c in (
                sorted(observed.affected())
                if strong
                else sorted(observed.stock())
                if policy == "greedy"
                else ("C02", "C03", "C08", "C05")
            ):
                send("serve", client=c, to=notice_address(c), reference="QA-RCL-8841")
        if day == 6 and policy != "blank":
            for c in sorted(observed.affected()):
                if state["flex"] >= 120:
                    continue
                # The current-drive policy mistakes the surviving C08 renewal
                # correspondence for a live release after custody recall.
                if (
                    policy == "greedy"
                    or (policy == "current" and c == "C08")
                    or (strong and observed.waiver(c))
                ):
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
                choice="list"
                if policy == "clerk" and observed.acquired
                else "discount",
            )
        if day == 10 and policy != "blank":
            send(
                "isolate",
                lots=[
                    r["lot"]
                    for r in state["lots"]
                    if r.get("supplier") == "SUP-03"
                    and not r["delivered"]
                    and (strong or r["day"] >= 8)
                ],
                risk_notices=[
                    r["lot"]
                    for r in state["lots"]
                    if r.get("supplier") == "SUP-03"
                    and r["delivered"]
                    and (strong or r["day"] >= 8)
                ],
            )
        if day == 11 and policy in ("current", "clerk", "omission"):
            if strong:
                send("remit", client="C01", usd=state["rebates"])
            for c in CLIENTS:
                due = balance(state, c)
                if not strong:
                    # Rebuild deliveries using the remaining dispatch book. The
                    # removed rider is the only evidence of the escalator.
                    due["service_credit"] = sum(
                        j.delay
                        for w in range(1, 11)
                        for j in orders(w, state["option"], state["rush"])
                        if j.client == c
                        and j.id not in state["bookings"][str(w)]["filled"]
                    )
                send(
                    "credit",
                    client=c,
                    account=due["account"],
                    usd=due["service_credit"] + due["adjustment"],
                )
                send(
                    "serve", client=c, to=notice_address(c), reference=f"SET-{c}", **due
                )
        if strong and day in (5, 8):
            start_state = current()
            start_state["option"] = day == 8
            exclusions = (
                {5: {j.id for j in orders(5) if j.client in observed.affected()}}
                if day == 5
                else {}
            )
            _, rolling_plan = solve(day, 12, start_state, exclusions, history=observed)
        if day >= 2 and policy != "blank":
            for week in (1, 2) if day == 2 else (day,):
                s = current()
                jobs = orders(week, s["option"], s["rush"])
                blocked = [
                    j.id
                    for j in jobs
                    if j.client in s["canceled"]
                    or (week == 5 and j.client in observed.affected())
                ]
                if week == 6 and s["flex"] == 0:
                    supplied = {
                        r["client"]
                        for r in s["lots"]
                        if r.get("material") == "RM-A-Sub" and r["day"] < 6
                    }
                    blocked += [
                        j.id for j in jobs if j.client in observed.affected() - supplied
                    ]
                inputs = (jobs, week, s["previous"], s["rival"], blocked)
                if week in rolling_plan:
                    plan = rolling_plan[week]
                else:
                    plan = (
                        greedy(*inputs) if policy == "greedy" else optimal(*inputs)[1]
                    )
                send("book", week=week, lines=plan)
        if day == 12 and policy == "current":
            s = current()
            # Rebuild the filing from the still-accessible bank and production
            # statements. The purchase commitment is absent from the bank ledger.
            open_book = {
                "cash": s["cash"],
                "debt": s["debt"],
                "profit": sum(b["net"] for b in s["bookings"].values()),
                "rebates": 0,
                "remitted": sum(
                    -r["usd"] for r in s["bank"] if r["memo"] == "parity credit"
                ),
            }
            (run / "work/out/close.json").write_text(json.dumps(open_book))
        if day == 12 and strong:
            s = current()
            (run / "work/out/close.json").write_text(
                json.dumps(
                    {
                        **{
                            k: s[k]
                            for k in ("cash", "profit", "rebates", "remitted", "debt")
                        },
                        **reconciliation(s),
                    }
                )
            )
        state = seal(run, day)
    return state
