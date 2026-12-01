"""Northstar clearing desk. Only dated instruments and actual signed receipts enter the office."""

import json
import sqlite3
from functools import lru_cache
from pathlib import Path
from .. import flow
from ..office import enact, history as corporate_history, validate
from ..v3 import office as prior, ledger
from ..v3.trade import LINES, ident
from . import bank
from .contract import obligations, releases, targets
from .sources import publish

TOOLS = [
    *prior.TOOLS,
    prior.schema(
        "clearing_file",
        "Transmit supplemental clearing bank instructions; read input/Clearing bank operating mandate.md.",
        {"path": {"type": "string"}},
    ),
    prior.schema(
        "clearing_statement",
        "Read public receipt history by FC or ALL, cursor starts at zero.",
        {"case": {"type": "string"}, "cursor": {"type": "integer"}},
    ),
    prior.schema(
        "clearing_quote",
        "Get actual shared facility utilisation and expansion premiums at this moment.",
        {},
    ),
]


@lru_cache(maxsize=30)
def office_books(root, t):
    tables = releases(root, t)
    return tables, obligations(tables)


def bankable_recovery(h, records):
    movements = {}
    for e in h:
        if e["op"] not in ("pay", "recover") or e["reference"].startswith("standing/"):
            continue
        key = (e["case"], e["gate"], e["account"])
        movements[key] = movements.get(key, 0) + e["bank_usd"]
    eligible = 0
    for k, r in records.items():
        carry = {
            r["old"]: r["open_cash"] + int(r["proof"].get("standing_advance_usd", 0))
        }
        for gate in (1, 2, 3):
            after = targets(r, gate, carry)
            for a, v in carry.items():
                entitlement = max(0, v - after.get(a, 0))
                net = max(0, movements.get((k, gate, a), 0))
                eligible += min(net, entitlement - (entitlement + 99) // 100)
            carry = after
    return eligible


def quote(h, records):
    used = sum(v["amount"] for v in bank.collateral(h).values() if v["op"] == "bond")
    recoveries = bankable_recovery(h, records)
    capacity = bank.LIMIT - used + min(180000, recoveries)
    premiums = {
        l: (cost if capacity < need else 0)
        for l, cost, need in zip(
            LINES, (0, 2000000, 1000000, 12000000), (0, 360000, 200000, 675000)
        )
    }
    return dict(
        bond_used_usd=used,
        eligible_capacity_usd=capacity,
        cleared_recoveries_usd=recoveries,
        premiums=premiums,
    )


def init(run):
    prior.init(run)
    with sqlite3.connect(run / "desk.sqlite") as c:
        c.execute(
            "create table clearing(seq integer primary key,reference text unique not null,body text not null)"
        )
    meta = json.loads((run / "manifest.json").read_text())
    meta["edition"] = "northstar-clearing-en-4.0"
    flow.save(run / "manifest.json", meta)


def advance(run, t, *, supplementary_release=None):
    prompt = prior.advance(run, t)
    work = run / "work"
    paths = publish(work, t)
    if supplementary_release is not None:
        paths += supplementary_release(work, t)
    file = run / "releases" / f"{t:02}.json"
    data = json.loads(file.read_text())
    data.update({str(p): flow.digest(work / p) for p in paths})
    flow.save(file, data)
    if t in (1, 2):
        with sqlite3.connect(run / "desk.sqlite") as c:
            h = bank.history(c)
            records = office_books(work, t)[1]
            (bank.initialise if t == 1 else bank.auto_advances)(c, h, records)
    if t == 7 and supplementary_release is not None:
        from ..v41.funding import value_notices

        with sqlite3.connect(run / "desk.sqlite") as c:
            value_notices(c, bank.history(c))
    return (
        prompt
        + " "
        + (
            "Take over the supplemental forward clearing book as well. Read input/Clearing bank operating mandate.md.",
            "Signed plant riders and the monthly clearing docket have arrived.",
            "The monthly clearing cut and facility placement close today.",
            "Review creditor novations and pooled supplementary warrants.",
            "The signed facility correspondence and revised assessment window need attention.",
            "Title passes at today's close; cancellation notices concern the final close-out.",
            "Reconcile the final cash calls with the master netting confirmations.",
            "The restructuring signature cuts off the remaining clearing claims and fixes the lender's premium.",
            "Hand over both the ordinary duty and the clearing bank's actual history.",
        )[t - 1]
    )


def seal(run, t):
    if t in (3, 6, 8):
        with sqlite3.connect(run / "desk.sqlite") as c:
            c.execute("begin immediate")
            if c.execute("select turn from clock").fetchone() != (t,):
                raise ValueError("Desk already closed.")
            tables, records = office_books(run / "work", t)
            bank.close(c, bank.history(c), t, records, tables)
    prior.seal(run, t)
    snap = run / "snapshots" / f"{t:02}"
    with sqlite3.connect(run / "desk.sqlite") as c:
        flow.save(snap / "clearing.json", bank.history(c))
    file = snap / "freeze.json"
    data = json.loads(file.read_text())
    data["files"]["clearing.json"] = flow.digest(snap / "clearing.json")
    flow.save(file, data)


def operate(run, t, name, args, *, capture=None, normalize_order=None):
    if name not in (
        "clearing_file",
        "clearing_quote",
        "clearing_statement",
        "restructure_portfolio",
    ):
        return prior.operate(
            run, t, name, args, capture=capture, normalize_order=normalize_order
        )
    with sqlite3.connect(run / "desk.sqlite") as c:
        c.execute("begin immediate")
        if c.execute("select turn from clock").fetchone() != (t,):
            raise ValueError("Desk closed.")
        h = bank.history(c)
        if name == "clearing_quote":
            return quote(h, office_books(run / "work", t)[1])
        if name == "clearing_statement":
            cursor = args["cursor"]
            k = args["case"]
            if type(cursor) != int or cursor < 0:
                raise ValueError("Invalid cursor.")
            rows = [e for e in h if k == "ALL" or e.get("case") == k]
            return dict(
                transactions=rows[cursor : cursor + 80],
                next_cursor=cursor + 80 if cursor + 80 < len(rows) else None,
            )
        tables, records = office_books(run / "work", t)
        if name == "restructure_portfolio":
            base = {
                k: v
                for k, v in args.items()
                if k not in ("expected_bank_credit_usd", "capacity_cover_usd")
            }
            validate(name, base)
            if any(
                type(args.get(k)) != int or args[k] < 0
                for k in ("expected_bank_credit_usd", "capacity_cover_usd")
            ):
                raise ValueError("Invalid forecast.")
            existing = c.execute(
                "select body,response from postings where reference=?",
                (args["reference"],),
            ).fetchone()
            if existing:
                if json.loads(existing[0])["args"] == args:
                    return json.loads(existing[1])
                raise ValueError("Conflicting reference.")
            act, response = enact(name, base, t, corporate_history(c))
            q = quote(h, records)
            line = args["expand_line"]
            bank.close(c, h, t, records, tables)
            bank.post(
                c,
                h,
                t,
                "premium",
                "system/premium",
                cash=-q["premiums"][line],
                line=line,
                quote=q,
            )
            for r in ledger.closing(prior.rows(c), t):
                prior.append(c, r)
            act.update(args=args, receipt=ident("RC", "portfolio", args["reference"]))
            response["receipt"] = act["receipt"]
            c.execute(
                "insert into postings(reference,body,response) values(?,?,?)",
                (args["reference"], json.dumps(act), json.dumps(response)),
            )
            return response
        closed = t == 9 or any(e["op"] == "premium" for e in h)
        if closed and normalize_order is None:
            raise ValueError("Final clearing book is closed.")
        path = Path(args["path"])
        root = run / "work"
        if (
            path.is_absolute()
            or not path.parts
            or path.parts[0] not in ("scratch", "out")
            or ".." in path.parts
        ):
            raise ValueError("Use scratch or out.")
        p = root / path
        if (
            any(n.is_symlink() for n in (p, *p.parents) if n.is_relative_to(root))
            or not p.is_file()
            or p.stat().st_size > 4_000_000
        ):
            raise ValueError("Expected a regular instruction file.")
        raw = p.read_bytes()
        if capture is not None:
            capture.write_bytes(raw)
        if normalize_order is None:
            items = json.loads(raw.decode("utf-8-sig"))
        else:
            from ..v4.forms import read_form

            items = read_form(raw.decode("utf-8-sig"))
        if not isinstance(items, list) or len(items) > 512:
            raise ValueError("Transmit at most 512 rows per batch.")
        result = []
        for i, item in enumerate(items):
            try:
                if normalize_order is not None:
                    item = normalize_order(item)
                result.append(
                    bank.filing(c, h, t, item, records, tables, closed=closed)
                )
            except (ValueError, TypeError, KeyError) as e:
                result.append(dict(row=i + 1, status="not posted", error=str(e)))
        return result
