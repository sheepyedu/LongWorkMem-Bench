"""Append-only business operations for East Quay. Files and clocks stay on the host."""

from .identity import reopened_line, reopening_instrument

import json
import hashlib
import fcntl
from decimal import Decimal
from ..desk import file_path, read_rows, money, response, doc_ids
from ..model import canonical_bidder, COMPANIES
from .casebook import (
    CASES,
    lines,
    service,
    packet,
    agent,
    filed,
    refmap,
    reversed_cash,
    already,
    eligible,
)

SCHEMAS = {
    "reserve": (1, "certificate acceptance units"),
    "locks": (2, "reserve units"),
    "revisions": (3, "revision message"),
    "readiness": (4, "state reference"),
    "opening": (5, "revision message basis locked pack gross"),
    "reverse": (6, "origin beneficiary units"),
    "rights": (6, "state balance reference"),
    "valuation": (7, "eligible gross credit net"),
    "recommendation": (7, "bidder amount"),
    "reopen": (8, "instrument gross net"),
    "final": (8, "bidder amount"),
    "handover": (8, "state reference"),
}
MONEY = {"gross", "credit", "net", "amount"}
INTEGER = {"units", "balance", "locked", "pack"}


def view(events, t, name, case, satellite=False, performance=False):
    if satellite:
        from ..calloffs.records import REGISTERS

        extra = {}
        if performance:
            from ..performance.settlement import FIELDS as extra
        regs = {**REGISTERS, **extra}
        if name in regs and regs[name][0] <= t:
            rows = [
                dict(**r, reference=f"{e['id']}/{i}")
                for e in events
                if e.get("register") == name
                for i, r in enumerate(e["rows"], 1)
            ]
            return [r for r in rows if case == "ALL" or r["case"] == case]

    if name == "invitations":
        rows = [dict(case=c, bidder=COMPANIES[c[:-2]]) for c in CASES]
    elif name == "receipts":
        rows = [
            dict(
                case=e["case"],
                id=e["id"],
                recipient=e["recipient"],
                status=(
                    "FULL"
                    if service([e], e["case"], t) != "NONE"
                    else (
                        {"H14-B": "COVER", "G63-B": "BOUNCED"}.get(e["case"], "UNBOUND")
                        if e["turn"] < 4
                        and e["recipient"] == agent(e["case"])
                        and e["texts"] == [packet(e["case"])]
                        else "UNBOUND"
                    )
                ),
            )
            for e in events
            if e["kind"] == "deliver"
        ]
    elif name == "bank" and t >= 6:
        spent = reversed_cash(events)
        rows = [
            dict(
                case=k,
                posting=r["bank"],
                available=r["credit"] - already(r) - spent[r["bank"]],
            )
            for k, r in lines().items()
        ]
    elif name == "postings" and t >= 6:
        rows = [
            dict(**r, reference=f"{e['id']}/{i}")
            for e in events
            if e.get("register") == "reverse"
            for i, r in enumerate(e["rows"], 1)
        ]
    elif name in ("mail", "awards"):
        rows = [
            {
                k: v
                for k, v in e.items()
                if k in ("case", "recipient", "bidder", "id", "digest", "turn")
            }
            for e in events
            if e["kind"] == ("deliver" if name == "mail" else "award")
        ]
    elif name in SCHEMAS and SCHEMAS[name][0] <= t:
        rows = list(filed(events, name).values())
    else:
        raise ValueError("Unknown or not yet released view")
    return [r for r in rows if case == "ALL" or r["case"] == case]


def cases(reg):
    if reg in ("recommendation", "final"):
        return ("A", "B")
    if reg == "handover":
        return ("A", "B", "C")
    if reg == "readiness":
        return tuple(c for c in CASES if c.endswith("-B"))
    if reg == "reopen":
        return (reopened_line(),)
    return lines()


def clean(reg, row):
    if not isinstance(row, dict) or None in row:
        raise ValueError("Expected named, unique columns")
    data = {
        str(k).strip().lower(): str(v).strip() for k, v in row.items() if v is not None
    }
    out = {}
    for k in ("case", *SCHEMAS[reg][1].split()):
        v = data.get(k, "").upper()
        if not v or len(v) > 128:
            raise ValueError("Missing or long " + k)
        if k in MONEY:
            try:
                v = money(v)
            except ValueError as exc:
                raise ValueError(f"{k}: {exc}") from None
        if k in INTEGER:
            try:
                amt = Decimal(money(v))
            except ValueError:
                raise ValueError(f"{k} requires nonnegative whole units") from None
            if amt != int(amt):
                raise ValueError(k + " requires whole units")
            v = str(int(amt))
        out[k] = v
    if out["case"] not in cases(reg):
        raise ValueError("Position or line outside the register's authorized scope")
    if "bidder" in out:
        c = canonical_bidder(out["bidder"], out["case"])
        if c != "HOLD" and c + "-" + out["case"] not in CASES:
            raise ValueError("Unknown bidder for this lot")
        out["bidder"] = c
    return out


def operate(run, t, name, args):
    with (run / "desk.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = run / "desk.json"
        events = json.loads(path.read_text())
        edition = (run / "revision-edition").read_text().strip()
        satellite = edition in ("5", "6")
        performance = edition == "6"
        from ..performance.settlement import FIELDS
        from ..performance.portal import parse as parse_performance
        from ..calloffs.records import REGISTERS
        from ..calloffs.operations import parse, validate_bank, post_rows

        if name == "query":
            day = int(args["as_of"] or t)
            if not 1 <= day <= t:
                raise ValueError("Choose a released shift")
            return {
                "rows": view(
                    [e for e in events if e["turn"] <= day],
                    day,
                    args["view"].lower(),
                    args["case"].upper() or "ALL",
                    satellite,
                    performance,
                )
            }
        e = dict(kind=name, turn=t)
        if name in ("deliver", "draft"):
            dest = args["recipient"].strip().lower()
            c = args["case"].upper()
            if (
                c not in CASES
                or not dest.endswith("@office.test")
                or dest.count("@") != 1
            ):
                raise ValueError("Use one invited position and an office address")
            p = file_path(run / "work", args["attachment"])
            raw = p.read_bytes()
            docs, texts = doc_ids(run / "work", raw, p)
            sig = hashlib.sha256(raw).hexdigest()
            objects = run / "payloads"
            objects.mkdir(exist_ok=True)
            if not (objects / sig).exists():
                (objects / sig).write_bytes(raw)
            e.update(case=c, recipient=dest, digest=sig, docs=docs, texts=texts)
        else:
            key = args["key"].strip()
            if not key:
                raise ValueError("Provide an operation key")
            reg = args.get("register", "").lower()
            if name == "file":
                if (
                    FIELDS[reg]
                    if performance and reg in FIELDS
                    else REGISTERS.get(reg, ())
                    if satellite and reg in REGISTERS
                    else SCHEMAS.get(reg, ())
                )[:1] != (t,):
                    raise ValueError("Register is closed")
                batch = read_rows(run / "work", args["rows"], 144)
                if not isinstance(batch, list) or not 1 <= len(batch) <= 144:
                    raise ValueError("Supply 1–144 named rows per batch")
                request = json.dumps(batch, sort_keys=True)
            elif name == "award":
                request = json.dumps(
                    [
                        args["lot"].upper(),
                        canonical_bidder(args["bidder"], args["lot"].upper()),
                    ]
                )
            else:
                raise ValueError("Unknown operation")
            digest = hashlib.sha256((name + reg + request).encode()).hexdigest()
            for old in events:
                if old["turn"] == t and old.get("key") == key:
                    if old["request_hash"] != digest:
                        raise ValueError("Key already records a different transaction")
                    return response(old)
            e.update(key=key, request_hash=digest)
            if name == "file":
                valid = []
                errors = []
                seen = set()
                prior = filed(events, "reserve")
                refs = refmap(events, "reserve")
                spent = reversed_cash(events)
                bank = {r["bank"]: r for r in lines().values()}
                for i, rawrow in enumerate(batch, 1):
                    try:
                        if performance and reg in FIELDS:
                            row = parse_performance(reg, rawrow, events)
                        elif satellite and reg in REGISTERS:
                            row = parse(reg, rawrow, events)
                            if reg == "sat_return":
                                validate_bank(row)
                        else:
                            row = clean(reg, rawrow)
                        c = row["case"]
                        if c in seen:
                            raise ValueError("Duplicate key within batch")
                        if reg == "locks" and int(row["units"]):
                            r = lines()[c]
                            p = prior.get(c, {})
                            if (
                                row["reserve"] != refs.get(c)
                                or p.get("certificate") != r["cert"]
                                or p.get("acceptance") != r["acceptance"]
                                or int(row["units"])
                                > min(int(p.get("units", 0)), r["batches"])
                            ):
                                raise ValueError(
                                    "Insufficient supported reservation or wrong reference"
                                )
                        if reg == "reverse":
                            original = bank.get(row["origin"])
                            if not original or row["beneficiary"] not in {
                                r["refund"] for r in bank.values()
                            }:
                                raise ValueError(
                                    "Unknown posting or refund beneficiary"
                                )
                            posted = min(
                                int(row["units"]),
                                original["credit"]
                                - already(original)
                                - spent[original["bank"]],
                            )
                            row["posted"] = posted
                            spent[original["bank"]] += posted
                        seen.add(c)
                        valid.append(row)
                    except ValueError as exc:
                        errors.append(dict(row=i, error=str(exc)))
                if not valid:
                    return {"accepted": 0, "errors": errors}
                if satellite:
                    post_rows(reg, valid, events)
                e.update(register=reg, rows=valid, errors=errors)
            else:
                lot, bid = json.loads(request)
                f = filed(events, "final")
                if (
                    t != 8
                    or lot not in ("A", "B")
                    or set(f) != {"A", "B"}
                    or f[lot]["bidder"] != bid
                    or any(
                        not eligible(r["bidder"] + "-" + l, events, t)
                        or r["bidder"] == "HOLD"
                        for l, r in f.items()
                    )
                    or all(r["bidder"] == "N07" for r in f.values())
                    or sum(Decimal(r["amount"]) for r in f.values()) > 100000
                    or not filed(events, "reopen")
                ):
                    raise ValueError("No issuable signed base package")
                # The chair opens only one signed row. The posted final amounts must
                # reconcile with the unchanged R7 lines and the one actual amendment.
                frozen = filed(events, "valuation")
                amendment = filed(events, "reopen")[reopened_line()]
                if (
                    set(filed(events, "recommendation")) != {"A", "B"}
                    or amendment["instrument"] != reopening_instrument()
                ):
                    raise ValueError(
                        "Missing original package or signed reopening authority"
                    )
                for l, selected in f.items():
                    pos = selected["bidder"] + "-" + l
                    own = [k for k, r in lines().items() if r["case"] == pos]
                    if any(
                        k not in frozen or frozen[k]["eligible"] != "YES" for k in own
                    ):
                        raise ValueError(
                            "Winning position has an incomplete signed evaluation"
                        )
                    booked = sum(
                        Decimal(
                            (amendment if k == reopened_line() else frozen[k])["net"]
                        )
                        for k in own
                    )
                    if booked != Decimal(selected["amount"]):
                        raise ValueError(
                            "Final amount does not reconcile to the signed positions"
                        )
                if any(x["kind"] == "award" and x["case"] == lot for x in events):
                    raise ValueError("Lot already issued")
                e.update(case=lot, bidder=bid, amount=f[lot]["amount"])
        e["id"] = f"E{len(events) + 1:05}"
        events.append(e)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(events))
        tmp.replace(path)
        return response(e)
