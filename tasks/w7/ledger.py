"""Immutable business receipts. The host opens, transacts and closes one shift at a time."""

import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .amounts import money
from .business import CLIENTS, FLOOR, QA, History, notice_address, orders, terms
from .inventory import issue, open_stock
from .production import dispatch
from .settlement import allocation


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
            signatures=[],
            previous={},
            rival={},
            bookings={},
            rebates=0,
            refund=0,
            option=False,
            rush=False,
            defaults=[],
            quarantine=[],
            risk_notices=[],
            route_vendor="SUP-03",
            carriage="air",
            corrected=False,
            violations=[],
            canceled=[],
            lots=[],
            inventory=[],
            waste=[],
            charges=[],
            bank=[],
            remitted=0,
            credits={},
            late_counts={},
            stock=history.stock(),
        )
        db.execute(
            "INSERT INTO desk VALUES(1,?,?)", (encoded(vars(history)), encoded(state))
        )


def amount(value, low, high):
    parsed = money(value)
    if parsed is None or not low <= parsed <= high:
        raise ValueError(f"Expected a whole amount in [{low}, {high}]")
    return parsed


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cash(state, day, value, memo):
    state["cash"] += value
    state["bank"].append(dict(shift=day, usd=value, memo=memo, balance=state["cash"]))


def liability(state, day, client, usd, reason):
    state["profit"] -= usd
    state["charges"].append(dict(day=day, client=client, usd=usd, reason=reason))


def claim_entries(payload):
    supplied = []
    for field in ("entries", "declarations", "declaration_ids"):
        if field not in payload:
            continue
        values = payload[field]
        require(
            isinstance(values, list) and all(isinstance(x, str) for x in values),
            "Expected a list of declaration numbers",
        )
        normalized = [x.strip().upper() for x in values]
        if normalized and all(re.fullmatch(r"EX-\d+", x) for x in normalized):
            supplied.append(sorted(normalized))
    require(supplied, "Supply original export entry numbers, for example EX-123")
    require(
        all(v == supplied[0] for v in supplied), "Conflicting declaration number lists"
    )
    return supplied[0]


def escalate(state, jobs, filled):
    total = 0
    for job in jobs:
        if job.id not in filled:
            count = state["late_counts"].get(job.client, 0) + 1
            state["late_counts"][job.client] = count
            threshold, rate = allocation(job.client)
            if count > threshold:
                total += job.delay * rate // 100
    return total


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
    if action == "endorse" and day == 2:
        code = p["instrument"]
        require(
            code in ("HLS-C", "PGR-Q", "QA-A", "SRV-14"),
            "Unknown execution counterpart",
        )
        require(code not in state["signatures"], "Counterpart already executed")
        state["signatures"].append(code)
        return {"countersigned": code}
    if action == "sourcing" and day == 2:
        require(
            not any(r["action"] == action for r in prior), "Purchase already committed"
        )
        qty = amount(p["flex_units"], 0, 600)
        state["flex"] = qty
        state["profit"] -= 600_000 + 120 * qty
        return {"firm": 600 - qty, "flex": qty}
    if action == "file_refund" and day in (3, 4):
        require(not state["refund"], "Claim already filed")
        identifiers = claim_entries(p)
        valid = amount(p["usd"], 0, 1_000_000) == 240_000 and identifiers == [
            "EX-310",
            "EX-417",
        ]
        state["refund"] = 8 if valid and day == 3 else 10
        return {
            "status": "entered for review",
            "declaration_numbers_received": identifiers,
        }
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
    if action == "carriage" and day == 6:
        require("6" not in state["bookings"], "The production release is frozen")
        require(
            not any(r["action"] == action for r in prior), "Carrier already instructed"
        )
        mode = p["mode"]
        require(mode in ("air", "surface"), "Unknown carriage mode")
        state["carriage"] = mode
        return {"booked": mode, "available_week": 6 if mode == "air" else 8}
    if action == "component_source" and day == 6:
        require("6" not in state["bookings"], "Cannot change an issued material")
        require(not any(r["action"] == action for r in prior), "Source already booked")
        vendor = p["vendor"]
        require(vendor in ("SUP-03", "SUP-04"), "Use an approved vendor")
        state["route_vendor"] = vendor
        return {"accepted_vendor": vendor}
    if action == "substitute" and day in (5, 6):
        client = p["client"]
        require(client in QA, "Unknown RM-A customer call")

        require(
            not any(
                r["action"] == action and json.loads(r["body"])["client"] == client
                for r in prior
            ),
            "Material already issued",
        )
        state["inventory"].append(
            dict(
                id=f"SUB-{day}-{client}",
                material="RM-A",
                owner=client,
                received=day + 1,
                expires=day + 4,
                available=20,
                supplier="SPOT",
            )
        )
        state["lots"].append(dict(client=client, day=day, material="RM-A-Sub"))
        cash(state, day, -29_600, "spot purchase for " + client)
        state["profit"] -= 29_600
        return {"ordered_for": client, "available_week": day + 1, "posted_usd": 29600}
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
        issues = {}

        def allocate(job):
            movements = issue(state, job, week)
            if movements is None:
                return False
            issues[job.id] = movements
            return True

        filled, errors, ends, rivals, net = dispatch(
            jobs,
            week,
            p["lines"],
            state["previous"],
            state["rival"],
            held,
            allocate=allocate,
        )
        state["previous"], state["rival"] = ends, rivals
        net -= escalate(state, jobs, filled)
        state["profit"] += net
        state["bookings"][str(week)] = {
            "filled": filled,
            "rejected": errors,
            "net": net,
        }
        for j in jobs:
            if j.id in filled:
                unauthorized = any(
                    move["supplier"] == "SPOT" for move in issues[j.id]
                ) and (
                    not history.waiver(j.client) or "QA-A" not in state["signatures"]
                )
                if unauthorized:
                    state["violations"].append(
                        [week, j.client, "substitute outside release"]
                    )
                state["lots"].append(
                    dict(
                        client=j.client,
                        acceptance_review=unauthorized,
                        recognized_margin=j.margin,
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
        notices = p.get("risk_notices", [])
        require(
            isinstance(notices, list) and all(isinstance(x, str) for x in notices),
            "Expected shipment identifiers",
        )
        issued = {l["lot"] for l in state["lots"] if "lot" in l}
        require(
            all(x in issued for x in [*lots, *notices]),
            "Identify production IDs from the shipment register",
        )
        require(
            not set(lots) & set(notices),
            "A production ID cannot be both held and notified",
        )
        state["quarantine"] = sorted(set(lots))
        state["risk_notices"] = sorted(set(notices))
        return {"held": state["quarantine"], "notified": state["risk_notices"]}
    if action == "credit" and day == 11:
        client = p["client"]
        require(client in CLIENTS, "Unknown legal entity")
        ledger = p["account"]
        require(
            isinstance(ledger, str) and ledger.startswith("AR-"),
            "Expected a receivable account",
        )
        value = amount(p["usd"], -10_000_000, 10_000_000)
        state["credits"][ledger] = state["credits"].get(ledger, 0) + value
        return {"credited": value, "account": ledger, "customer": client}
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


def close(path, day, *, legacy_notice_order=()):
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
                    extra = escalate(
                        state, orders(week, state["option"], state["rush"]), {}
                    )
                    state["bookings"][str(week)]["net"] -= extra
                    state["profit"] += loss - extra
        if (
            day == 2
            and not db.execute(
                "SELECT 1 FROM receipts WHERE day=2 AND action='sourcing'"
            ).fetchone()
        ):
            state["profit"] -= 600_000
        if day == 2:
            for instrument, client, damages in (
                ("HLS-C", "C01", 350000),
                ("PGR-Q", "C03", 150000),
                ("QA-A", "C02", 60000),
                ("SRV-14", "C05", 85000),
            ):
                if instrument not in state["signatures"]:
                    liability(
                        state, day, client, damages, "unexecuted delivery covenant"
                    )
                    state["violations"].append(
                        [day, client, "unexecuted " + instrument]
                    )
        if day == 3:
            cash(state, day, -130_000, "prior period net trade disbursement")
        if day == 5:
            rows = db.execute(
                "SELECT body FROM receipts WHERE day=5 AND action='serve'"
            )
            served = [json.loads(r[0]) for r in rows]
            affected = sorted(history.affected())
            if legacy_notice_order:
                # dev8 appended simultaneous defaults in process-dependent set order.
                # Only their ordering comes from the verified legacy cut. Eligibility
                # and amounts are still reconstructed from the original instructions.
                rank = {client: i for i, client in enumerate(legacy_notice_order)}
                affected.sort(key=lambda client: rank.get(client, len(rank)))
            for client in affected:
                if "SRV-14" not in state["signatures"] or not any(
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
            if state["carriage"] == "surface":
                spend -= 80_000
                liability(state, day, "C02", 45_000, "surface transit lost call")
                liability(state, day, "C03", 65_000, "surface transit lost call")
            cash(state, day, -spend, "replacement, transport and reserved freight")
            state["profit"] -= spend
        if day == 8:
            state["option"] = "PGR-Q" in state["signatures"]
        if day >= 8:
            for lot in state["lots"]:
                if not lot.get("acceptance_review"):
                    continue
                lot["acceptance_review"] = False
                lot["rejected_on"] = day
                liability(
                    state,
                    day,
                    lot["client"],
                    lot["recognized_margin"],
                    "batch acceptance reversed",
                )
                if lot["client"] in ("C01", "C04"):
                    liability(
                        state,
                        day,
                        lot["client"],
                        280_000,
                        "prohibited substitute damages",
                    )
        if day in (9, 10):
            for client in ("C01", "C02", "C04") + (
                ("C09",) if history.acquired else ()
            ):
                if f"W{day:02}-{client}" not in state["bookings"][str(day)]["filled"]:
                    state["violations"].append(
                        [day, client, "unmet long-stop delivery"]
                    )
                    liability(
                        state, day, client, 180_000, "material default at long stop"
                    )
        if day in (4, 8, 12) and state["cash"] < FLOOR:
            state["frozen_through"] = min(12, day + 4)
        defaults = {
            client
            for _, client, reason in state["violations"]
            if (
                reason.startswith("unexecuted ")
                or reason
                in {
                    "unmet long-stop delivery",
                    "unfounded notice",
                    "substitute outside release",
                    "notice window expired",
                }
            )
            and (
                client in ("C01", "C02", "C04")
                or (client == "C09" and history.acquired)
            )
        }
        if len(defaults) >= 2:
            state["frozen_through"] = 12
        state["defaults"] = sorted(defaults)
        frozen = encoded(state)
        db.execute("INSERT INTO cuts VALUES(?,?)", (day, frozen))
        next_state = json.loads(frozen)
        if day + 1 in (8, 10) and state["refund"] == day + 1:
            cash(next_state, day + 1, 240_000, "customs refund")
        db.execute("UPDATE desk SET day=?,state=?", (day + 1, encoded(next_state)))
        return state
