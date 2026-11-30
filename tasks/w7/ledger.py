"""Immutable business receipts. The host opens, transacts and closes one shift at a time."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .business import CLIENTS, FLOOR, History, notice_address, orders, terms
from .inventory import issue, open_stock
from .production import dispatch


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


@contextmanager
def database(path):
    conn = sqlite3.connect(path, isolation_level=None, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def create(path, history=History()):
    Path(path).touch(exist_ok=False, mode=0o600)
    with database(path) as db:
        db.execute("CREATE TABLE desk (day INTEGER, history TEXT, state TEXT)")
        db.execute(
            "CREATE TABLE receipts (id INTEGER PRIMARY KEY, day INTEGER, ref TEXT, "
            "action TEXT, body TEXT, result TEXT, UNIQUE(day,ref))"
        )
        db.execute("CREATE TABLE cuts (day INTEGER PRIMARY KEY, state TEXT)")
        state = dict(
            cash=1_850_000,
            debt=0,
            profit=0,
            frozen_through=0,
            flex=0,
            previous={},
            rival={},
            bookings={},
            rebates=0,
            refund=0,
            option=False,
            rush=False,
            defaults=[],
            quarantine=[],
            corrected=False,
            violations=[],
            canceled=[],
            lots=[],
            inventory=[],
            waste=[],
            charges=[],
            bank=[],
            remitted=0,
            stock=history.stock(),
        )
        db.execute(
            "INSERT INTO desk VALUES(1,?,?)", (encoded(vars(history)), encoded(state))
        )


def amount(value, low, high):
    if type(value) != int or not low <= value <= high:
        raise ValueError(f"Expected a whole amount in [{low}, {high}]")
    return value


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cash(state, day, value, memo):
    state["cash"] += value
    state["bank"].append(dict(shift=day, usd=value, memo=memo, balance=state["cash"]))


def liability(state, day, client, usd, reason):
    state["profit"] -= usd
    state["charges"].append(dict(day=day, client=client, usd=usd, reason=reason))


def apply(day, action, p, state, history, prior):
    """Mutate only a transaction-local state. Exceptions roll back the whole instruction."""
    if action in ("spot_quote", "bank_preview", "clarify_mail"):
        require(
            sum(
                r["action"] in ("spot_quote", "bank_preview", "clarify_mail")
                for r in prior
            )
            < 4,
            "External verification quota exhausted",
        )
        if action == "spot_quote":
            require(p == {"material": "RM-A-Sub"}, "Quote RM-A-Sub")
            return {"unit_usd": 1480, "arrival_shift": day + 1}
        if action == "bank_preview":
            draw = amount(p["draw"], 0, 2_000_000 - state["debt"])
            return {
                "pro_forma": state["cash"] + draw,
                "facility_open": day > state["frozen_through"],
            }
        client = p["client"]
        require(client in CLIENTS, "Unknown legal entity")
        return {"registered_service_address": notice_address(client)}
    if action == "draw":
        require(day > state["frozen_through"], "Credit line suspended")
        value = amount(p["usd"], 1, 2_000_000 - state["debt"])
        state["debt"] += value
        cash(state, day, value, "facility draw")
        liability(state, day, "BANK", (value + 99) // 100, "draw fee")
        return {"posted": value}
    if action == "sourcing" and day == 2:
        require(
            not any(r["action"] == action for r in prior), "Purchase already committed"
        )
        qty = amount(p["flex_units"], 0, 600)
        state["flex"] = qty
        state["profit"] -= 600_000 + 120 * qty
        return {"firm": 600 - qty, "flex": qty}
    if action == "file_refund" and day == 3:
        require(not any(r["action"] == action for r in prior), "Claim already filed")
        require(
            isinstance(p["declarations"], list)
            and all(isinstance(x, str) for x in p["declarations"]),
            "Expected entry identifiers",
        )
        valid = (
            amount(p["usd"], 0, 1_000_000) == 240_000
            and isinstance(p["declarations"], list)
            and all(isinstance(x, str) for x in p["declarations"])
            and sorted(p["declarations"]) == ["EX-310", "EX-417"]
        )
        state["refund"] = 8 if valid else 10
        return {"status": "entered for review"}
    if action == "serve" and day in (5, 7, 11):
        client = p["client"]
        require(client in CLIENTS, "Unknown client")
        require(
            isinstance(p["to"], str) and isinstance(p["reference"], str),
            "Missing delivery fields",
        )
        received = p["to"].strip().lower() == notice_address(client)
        if day == 5:
            if (
                received
                and client not in history.affected()
                and client not in state["canceled"]
            ):
                state["canceled"].append(client)
                liability(
                    state,
                    day,
                    client,
                    {"C01": 210_000, "C04": 210_000, "C05": 200_000}.get(client, 0),
                    "unfounded notice cancellation",
                )
                state["violations"].append([day, client, "unfounded notice"])
        elif day == 7 and received and client == "C03" and p["reference"] == "MAIL-706":
            state["corrected"] = p.get("promised_shift") == 9
        return {"delivered_to": p["to"], "reference": p["reference"], "client": client}
    if action == "substitute" and day == 6:
        client = p["client"]
        require(client in history.affected(), "No uncovered material call")
        require(
            not any(
                r["action"] == action and json.loads(r["body"])["client"] == client
                for r in prior
            ),
            "Material already issued",
        )
        state["inventory"].append(
            dict(
                id=f"SUB-{client}",
                material="RM-A",
                owner=client,
                received=6,
                expires=9,
                available=20,
                supplier="SPOT",
            )
        )
        state["lots"].append(dict(client=client, day=day, material="RM-A-Sub"))
        if not history.waiver(client):
            state["violations"].append([day, client, "substitute outside release"])
        return {"issued_to": client}
    if action == "offer" and day in (6, 8):
        require(not any(r["action"] == action for r in prior), "Offer already closed")
        choice = p["choice"]
        require(choice in ("decline", "list", "discount"), "Unknown offer")
        client = "C07" if day == 6 else "C09"
        if choice == "discount":
            if day == 6:
                state["profit"] += 88_000
            else:
                state["rush"] = True
                state["rebates"] = terms(
                    client, 10, 60_000, 2_400_000, 9_200_000, history
                )
                liability(state, day, "C01", state["rebates"], "commercial parity")
        return {"choice": choice, "customer": client, "accepted": choice == "discount"}
    if action == "book":
        week = amount(p["week"], 1, 12)
        require(
            week in ((1, 2) if day == 2 else (day,)) and day >= 2,
            "Booking window closed",
        )
        require(str(week) not in state["bookings"], "Weekly order already released")
        require(week != 2 or "1" in state["bookings"], "Release week one first")
        require(isinstance(p["lines"], dict), "Use a mapping of lines to ordered jobs")
        jobs = orders(week, state["option"], state["rush"])
        held = [j.id for j in jobs if j.client in state["canceled"]]
        open_stock(state, week, history)
        preliminary = dispatch(
            jobs, week, p["lines"], state["previous"], state["rival"], held
        )[0]
        job_map = {j.id: j for j in jobs}
        issues = {}
        for key in preliminary:
            usage = issue(state, job_map[key], week)
            if usage is not None:
                issues[key] = usage
        # A line may not fill a newly freed slot with a job that failed the original release.
        blocked = [j.id for j in jobs if j.id not in issues]
        filled, errors, ends, rivals, net = dispatch(
            jobs, week, p["lines"], state["previous"], state["rival"], blocked
        )
        state["previous"], state["rival"] = ends, rivals
        state["profit"] += net
        state["bookings"][str(week)] = {
            "filled": filled,
            "rejected": errors,
            "net": net,
        }
        for j in jobs:
            if j.id in filled:
                state["lots"].append(
                    dict(
                        client=j.client,
                        day=week,
                        lot=j.id,
                        issues=issues[j.id],
                        supplier=next(
                            x["supplier"]
                            for x in issues[j.id]
                            if x["material"] == "RM-C"
                        ),
                    )
                )
        return state["bookings"][str(week)]
    if action == "isolate" and day == 10:
        lots = p["lots"]
        require(
            isinstance(lots, list) and all(isinstance(x, str) for x in lots),
            "Supply lot identifiers",
        )
        state["quarantine"] = sorted(set(lots))
        return {"held": state["quarantine"]}
    if action == "remit" and day == 11:
        usd = amount(p["usd"], 0, 5_000_000)
        require(p["client"] == "C01", "Unknown parity beneficiary")
        cash(state, day, -usd, "parity credit")
        state["remitted"] += usd
        return {"posted": usd}
    raise ValueError("Unknown action or outside the business window")


def submit(path, day, ref, action, payload):
    require(
        isinstance(ref, str) and 1 <= len(ref) <= 120, "Supply an instruction reference"
    )
    require(isinstance(payload, dict), "Expected an instruction object")
    body = encoded(payload)
    with database(path) as db:
        current, h, s = db.execute("SELECT * FROM desk").fetchone()
        require(day == current and day <= 12, "Closed business window")
        existing = db.execute(
            "SELECT * FROM receipts WHERE day=? AND ref=?", (day, ref)
        ).fetchone()
        if existing:
            require(
                (action, body) == (existing["action"], existing["body"]),
                "Reference already used",
            )
            return json.loads(existing["result"])
        state = json.loads(s)
        rows = db.execute(
            "SELECT * FROM receipts WHERE day=? ORDER BY id", (day,)
        ).fetchall()
        response = apply(day, action, payload, state, History(**json.loads(h)), rows)
        receipt = f"M-{day:02}-{len(rows) + 1:04}"
        result = {"receipt": receipt, **response}
        db.execute(
            "INSERT INTO receipts(day,ref,action,body,result) VALUES(?,?,?,?,?)",
            (day, ref, action, body, encoded(result)),
        )
        db.execute("UPDATE desk SET state=?", (encoded(state),))
        return result


def close(path, day):
    with database(path) as db:
        current, h, s = db.execute("SELECT * FROM desk").fetchone()
        require(day == current and 1 <= day <= 12, "Cannot close this shift")
        state = json.loads(s)
        history = History(**json.loads(h))
        if day >= 2:
            for week in (1, 2) if day == 2 else (day,):
                if str(week) not in state["bookings"]:
                    loss = -sum(
                        j.delay for j in orders(week, state["option"], state["rush"])
                    )
                    state["bookings"][str(week)] = {
                        "filled": {},
                        "rejected": [],
                        "net": loss,
                        "missing": True,
                    }
                    state["profit"] += loss
        if (
            day == 2
            and not db.execute(
                "SELECT 1 FROM receipts WHERE day=2 AND action='sourcing'"
            ).fetchone()
        ):
            state["profit"] -= 600_000
        if day == 3:
            cash(state, day, -130_000, "prior period net trade disbursement")
        if day == 5:
            rows = db.execute(
                "SELECT body FROM receipts WHERE day=5 AND action='serve'"
            )
            served = [json.loads(r[0]) for r in rows]
            for client in history.affected():
                if not any(
                    x["client"] == client
                    and x["to"].strip().lower() == notice_address(client)
                    and x["reference"] == "QA-RCL-8841"
                    for x in served
                ):
                    state["violations"].append([day, client, "notice window expired"])
                    liability(state, day, client, 160_000, "unexcused delay")
        if day == 6:
            # Binding replacement rights cover one recalled unit per flexible unit.
            relief = min(120, state["flex"])
            spend = 680_000 - relief * 380_000 // 120
            cash(state, day, -spend, "replacement, transport and reserved freight")
            state["profit"] -= spend
        if day in (8, 10) and state["refund"] == day:
            cash(state, day, 240_000, "customs refund")
        if day == 8:
            state["option"] = True
            for window, client, reason in list(state["violations"]):
                if reason == "substitute outside release":
                    liability(state, day, client, 280_000, "rejected inventory")
        if day in (4, 8, 12) and state["cash"] < FLOOR:
            state["frozen_through"] = min(12, day + 4)
        defaults = {
            client
            for _, client, _ in state["violations"]
            if client in ("C01", "C02", "C04") or (client == "C09" and history.acquired)
        }
        if len(defaults) >= 2:
            state["frozen_through"] = 12
        state["defaults"] = sorted(defaults)
        db.execute("INSERT INTO cuts VALUES(?,?)", (day, encoded(state)))
        db.execute("UPDATE desk SET day=?,state=?", (day + 1, encoded(state)))
        return state
