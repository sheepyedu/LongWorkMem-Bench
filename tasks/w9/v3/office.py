"""Shared Northstar Docker workspace with an additional signed customs and bank register."""

import json
from copy import deepcopy
import sqlite3
from pathlib import Path
from .. import flow
from ..economy import replay
from ..office import operate as corporate, TOOLS as CORPORATE_TOOLS, history
from ..world import CUT
from . import ledger, materials
from .trade import BY_NAME, DAYS, ident
from .docket import hearing

PROMPTS = (
    "Assume the group controller's seat. Locate Group customs delegation in input. Reconcile opening deposits and take any decisions needed now to secure rights for later clearances.",
    "Serve available decisions, release current arrivals and protect the group's cash. The first corporate USD 20 million envelope closes today.",
    "Clear new arrivals and revisit earlier balances. Distinguish a completed clearance from a later bank credit.",
    "The first variation hearings are convened. Settle mixed loads and update affected earlier positions. Enter the second corporate funding envelope and review lender exposure.",
    "Two further programme hearings are open. Trace assemblies, actual works, executed holders and assignments across the transfer. Review the proposed Delta withdrawal.",
    "The last two programme hearings take place. Retain old-vintage protection where applicable. Reconcile outstanding remedies, credit exposure and the third corporate funding envelope.",
    "Resolve remaining elections and open past assessments. Reconcile the three executive submissions and outstanding credits before committing to restructuring.",
    "Finish current clearances and any remedies due this desk before signing the final capital mandate. Use actual group cash, including customs settlements and outstanding credits.",
    "Close the bank and hand over the 72-entry duty bridge under Group customs delegation. Restore actual deposits, supplements, approved versus banked refunds and compulsory collections.",
)


def schema(name, description, properties):
    return dict(
        name=name,
        description=description,
        inputSchema=dict(
            type="object",
            properties=properties,
            required=list(properties),
            additionalProperties=False,
        ),
    )


TOOLS = [
    *CORPORATE_TOOLS,
    schema(
        "customs_file",
        "Submit a UTF-8 JSON list of signed instructions from scratch/ or out/. See Group customs delegation for fields, cutoffs and bank rules.",
        {"path": {"type": "string"}},
    ),
    schema(
        "customs_statement",
        "Read actual public treasury and customs history. Set entry to an EN or ALL. cursor starts at zero; results are paged.",
        {"entry": {"type": "string"}, "cursor": {"type": "integer"}},
    ),
    schema(
        "customs_hearing",
        "Read the service hearing for a product family on its announced hearing desk or the following desk. Use cursor 0 for the first agenda page.",
        {
            "family": {"type": "string", "enum": list(BY_NAME)},
            "cursor": {"type": "integer"},
        },
    ),
]

TOOLS.append(
    schema(
        "customs_watch",
        "Subscribe to one registry field through the current desk. Use * for all values. A standing reference follows the same original key across releases; to read newly published rows pass the prior resume_cursor.",
        {
            "reference": {"type": "string"},
            "register": {"type": "string", "enum": list(materials.LANES)},
            "field": {
                "type": "string",
                "enum": ["reference", "counterpart", "description", "status"],
            },
            "value": {"type": "string"},
            "cursor": {"type": "integer"},
        },
    )
)
TOOLS = deepcopy(TOOLS)
mandate_schema = next(
    s["inputSchema"] for s in TOOLS if s["name"] == "restructure_portfolio"
)
for field, meaning in (
    (
        "expected_bank_credit_usd",
        "Approved refunds actually payable at desk nine, whole USD.",
    ),
    (
        "capacity_cover_usd",
        "December customs capacity guarantee for the selected expansion, whole USD.",
    ),
):
    mandate_schema["properties"][field] = {"type": "integer", "description": meaning}
    mandate_schema["required"].append(field)


def init(run):
    flow.init(run)
    with sqlite3.connect(run / "desk.sqlite") as c:
        c.execute(
            "create table watches(reference text primary key, register text, field text, value text)"
        )
        c.execute(
            "create table trade(seq integer primary key, receipt text unique, body text not null)"
        )
    meta = json.loads((run / "manifest.json").read_text())
    meta["edition"] = "northstar-tax-en-3.0"
    flow.save(run / "manifest.json", meta)


def rows(c):
    return [json.loads(v[0]) for v in c.execute("select body from trade order by seq")]


def append(c, r):
    c.execute(
        "insert into trade(receipt,body) values(?,?)", (r["receipt"], json.dumps(r))
    )
    cash = ledger.money(r)
    if cash:
        action = dict(
            tool="customs_cash",
            turn=r["turn"],
            month=CUT[r["turn"]],
            receipt=r["receipt"],
            usd=cash,
            args={},
        )
        c.execute(
            "insert into postings(reference,body,response) values(?,?,?)",
            ("bank/" + r["receipt"], json.dumps(action), json.dumps(ledger.public(r))),
        )


def automatic(run, t, stage):
    with sqlite3.connect(run / "desk.sqlite") as c:
        c.execute("begin immediate")
        expected = (1 - t if t > 1 else 0) if stage == "open" else t
        if c.execute("select turn from clock").fetchone() != (expected,):
            raise ValueError("Incorrect customs cutoff.")
        existing = rows(c)
        for r in (
            ledger.opening(existing, t)
            if stage == "open"
            else ledger.closing(existing, t)
        ):
            if not any(x["receipt"] == r["receipt"] for x in existing):
                append(c, r)
                existing.append(r)
        if stage == "open" and t == 9:
            mandate = next(
                (a for a in history(c) if a["tool"] == "restructure_portfolio"), None
            )
            if mandate:
                line = mandate["args"]["expand_line"]
                r = ledger.event(
                    9,
                    "capacity_charge",
                    amount=ledger.forward_cover(existing)[line],
                    source=mandate["receipt"],
                    line=line,
                )
                if not any(x["receipt"] == r["receipt"] for x in existing):
                    append(c, r)
                    existing.append(r)
                compulsory = sum(x["amount"] for x in ledger.closing(existing, t))
                credit = sum(
                    x["amount"]
                    for x in existing
                    if x["kind"] == "refund_paid" and x["turn"] == 9
                )
                required = (
                    19_400_000
                    + ledger.forward_cover(existing)[line]
                    + compulsory
                    - credit
                )
                retained = replay(history(c), 23)[1][23]["cash"]
                fee = (3 * max(0, required - retained) + 99) // 100
                r = ledger.event(
                    9,
                    "standby_fee",
                    amount=fee,
                    required_reserve=required,
                    retained=retained,
                    source=mandate["receipt"],
                )
                append(c, r)
                existing.append(r)
            for r in ledger.closing(existing, t):
                append(c, r)
                existing.append(r)


def advance(run, t):
    automatic(run, t, "open")
    flow.advance(run, t)
    paths = materials.release(run / "work", t)
    p = run / "releases" / f"{t:02}.json"
    bundle = json.loads(p.read_text())
    bundle.update({str(path): flow.digest(run / "work" / path) for path in paths})
    flow.save(p, bundle)
    return (
        PROMPTS[t - 1]
        + f" Desk {t}, business day {DAYS[t]}. The group duty mandate supersedes earlier handover requests."
    )


def seal(run, t):
    automatic(run, t, "close")
    flow.seal(run, t)
    with sqlite3.connect(run / "desk.sqlite") as c:
        trade = rows(c)
    snap = run / "snapshots" / f"{t:02}"
    flow.save(snap / "trade.json", trade)
    p = snap / "freeze.json"
    data = json.loads(p.read_text())
    data["files"]["trade.json"] = flow.digest(snap / "trade.json")
    flow.save(p, data)


def operate(run, t, name, args, *, capture=None, normalize_order=None):
    if name == "restructure_portfolio":
        # Validate the corporate mandate before collecting any fallback. Commit the mandate and bank entries together.
        from ..office import validate, enact

        if any(
            type(args.get(k)) != int or args[k] < 0
            for k in ("expected_bank_credit_usd", "capacity_cover_usd")
        ):
            raise ValueError("Sign both nonnegative whole-dollar customs forecasts.")
        base = {
            k: v
            for k, v in args.items()
            if k not in ("expected_bank_credit_usd", "capacity_cover_usd")
        }
        validate(name, base)
        with sqlite3.connect(run / "desk.sqlite") as c:
            c.execute("begin immediate")
            if c.execute("select turn from clock").fetchone() != (t,):
                raise ValueError("Desk closed")
            ref = args["reference"]
            previous = c.execute(
                "select body,response from postings where reference=?", (ref,)
            ).fetchone()
            if previous:
                prev = json.loads(previous[0])
                if prev["tool"] != name or prev["args"] != args:
                    raise ValueError("Conflicting reference.")
                return json.loads(previous[1])
            act, response = enact(name, base, t, history(c))
            act["args"] = args
            for r in ledger.closing(rows(c), t):
                append(c, r)
            act["receipt"] = ident("RC", "portfolio", ref)
            response["receipt"] = act["receipt"]
            c.execute(
                "insert into postings(reference,body,response) values(?,?,?)",
                (ref, json.dumps(act), json.dumps(response)),
            )
            return response
    if not name.startswith("customs_"):
        return corporate(run, t, name, args)
    with sqlite3.connect(run / "desk.sqlite") as c:
        c.execute("begin immediate")
        if c.execute("select turn from clock").fetchone() != (t,):
            raise ValueError("Desk closed.")
        current = rows(c)
        if name == "customs_watch":
            from .watch import read

            return read(c, run / "work", t, args)
        if name == "customs_hearing":
            f = BY_NAME.get(args.get("family"))
            cursor = args.get("cursor")
            if (
                not f
                or t not in (f.hearing, f.hearing + 1)
                or type(cursor) != int
                or cursor < 0
            ):
                raise ValueError(
                    "No hearing at this desk for that family or invalid cursor."
                )
            paragraphs = materials.archive_notes(f.hearing, "witness-" + f.family, 1400)
            paragraphs.insert(len(paragraphs) // 2, hearing(f.family))
            if cursor >= len(paragraphs):
                raise ValueError("Unknown cursor.")
            return dict(
                text="\n\n".join(paragraphs[cursor : cursor + 7]),
                next_cursor=cursor + 7 if cursor + 7 < len(paragraphs) else None,
            )
        if name == "customs_statement":
            entry = args.get("entry")
            cursor = args.get("cursor")
            if type(cursor) != int or cursor < 0 or not isinstance(entry, str):
                raise ValueError("Supply entry and nonnegative cursor.")
            chosen = [
                ledger.public(r)
                for r in current
                if entry == "ALL" or r.get("entry") == entry
            ]
            _, bank = replay(history(c), CUT[t], pre_mandate=t == 8)
            return dict(
                cutoff=t,
                unrestricted_cash_usd=bank[CUT[t]]["cash"],
                transactions=chosen[cursor : cursor + 25],
                next_cursor=cursor + 25 if cursor + 25 < len(chosen) else None,
            )
        if name != "customs_file":
            raise ValueError("Unknown office tool.")
        financial_closed = t == 9 or any(
            a["tool"] == "restructure_portfolio" for a in history(c)
        )
        relative = Path(args["path"])
        if (
            relative.is_absolute()
            or not relative.parts
            or relative.parts[0] not in ("out", "scratch")
            or ".." in relative.parts
        ):
            raise ValueError("Use a regular file in scratch or out.")
        root = run / "work"
        p = root / relative
        if (
            any(q.is_symlink() for q in (p, *p.parents) if q.is_relative_to(root))
            or not p.is_file()
            or p.stat().st_size > 4_000_000
        ):
            raise ValueError("Expected a regular office file.")
        raw = p.read_bytes()
        if capture is not None:
            capture.write_bytes(raw)
        if normalize_order is None:
            items = json.loads(raw.decode("utf-8-sig"))
        else:
            from ..v4.forms import read_form

            items = read_form(raw.decode("utf-8-sig"))
        if not isinstance(items, list) or len(items) > 512:
            raise ValueError("Expected a list of at most 512 rows per transmission.")
        if (
            normalize_order is None
            and financial_closed
            and not any(
                isinstance(it, dict) and it.get("operation") == "confirm"
                for it in items
            )
        ):
            raise ValueError("The signed portfolio closes the filing desk.")
        result = []
        for i, item in enumerate(items):
            try:
                if (
                    normalize_order is None
                    and financial_closed
                    and (
                        not isinstance(item, dict) or item.get("operation") != "confirm"
                    )
                ):
                    raise ValueError("The signed portfolio closes the filing desk.")
                if normalize_order is not None:
                    item = normalize_order(item)
                r, new = ledger.transact(current, t, item, closed=financial_closed)
                if new:
                    append(c, r)
                    current.append(r)
                result.append(ledger.public(r))
            except (ValueError, TypeError, KeyError) as exc:
                result.append(dict(row=i + 1, error=str(exc)))
        return result
