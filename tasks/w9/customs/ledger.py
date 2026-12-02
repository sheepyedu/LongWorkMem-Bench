"""Northstar customs register. Decisions, cash movements and acknowledgements are distinct."""

from collections import defaultdict
from .trade import (
    BY_NAME,
    ENTRY,
    deposit,
    due,
    ident,
    reassessment,
    terms,
    pools,
    succession,
)


def beneficiary(e, turn):
    f = BY_NAME[e.family]
    if e.index % 4 in (0, 3) and turn >= f.hearing:
        return ident("BA", e.family, "trust")
    return ident("BA", e.family, "operating")


def deadline(e, rights, turn=9):
    f = BY_NAME[e.family]
    rv = reassessment(e)
    if turn >= 8 and e.index in (0, 1, 4, 7):
        return 8
    if e.index < 2:
        return (
            f.hearing + 1
            if rights
            and rights["filed"] <= terms(f)["hold_until"]
            and rights.get("served", 99) <= min(turn, 4)
            else 3
        )
    pool_days = [
        issued + 1
        for issued, _, _, members, _ in pools()
        if issued <= turn and any(en == e.entry for en, *_ in members)
    ]
    return min(
        8,
        max(
            e.turn + 1,
            *pool_days,
            rv[0] + 1 if rv and rv[0] <= turn else 0,
            f.hearing + 1 if e.turn >= f.hearing - 1 else 0,
        ),
    )


def positions(rows):
    rights = {}
    for r in rows:
        k = r["kind"]
        f = r.get("family")
        if k == "petition" and r["valid"]:
            rights[f] = dict(filed=r["turn"], served=99, elected=99)
        if k == "service" and r["valid"]:
            rights[f]["served"] = r["turn"]
        if k == "election" and r["valid"]:
            rights[f]["elected"] = r["turn"]
    return rights


def balances(rows):
    paid = defaultdict(int)
    pending = defaultdict(int)
    bank = defaultdict(int)
    for r in rows:
        e = r.get("entry")
        k = r["kind"]
        if k in ("opening", "clear", "fallback", "supplement", "enforcement"):
            paid[e] += r["amount"]
        if k == "refund_approved":
            pending[e] += r["amount"]
        if k == "refund_paid":
            pending[e] -= r["amount"]
            paid[e] -= r["amount"]
            bank[e] += r["amount"]
    return paid, pending, bank


def money(r):
    if r["kind"] in (
        "opening",
        "clear",
        "fallback",
        "supplement",
        "enforcement",
        "late_fee",
        "capacity_charge",
        "standby_fee",
    ):
        return -r["amount"]
    if r["kind"] == "refund_paid":
        return r["amount"]
    return 0


def normalize(s):
    return str(s).strip().casefold()


def event(turn, kind, **data):
    rec = ident(
        "BR",
        turn,
        kind,
        data.get("family", ""),
        data.get("entry", ""),
        data.get("ref", ""),
        data.get("source", ""),
    )
    return dict(turn=turn, kind=kind, receipt=rec, **data)


def transact(rows, turn, item, *, closed=False):
    """A properly signed instruction is final for the same object, operation and desk."""
    if not isinstance(item, dict):
        raise ValueError("Each filing must be an object.")
    kind = item.get("operation")
    if kind not in (
        "petition",
        "service",
        "election",
        "clear",
        "confirm",
        "refund",
        "supplement",
    ):
        raise ValueError("Unknown operation.")
    ref = item.get("reference")
    if not isinstance(ref, str) or not ref.strip() or len(ref) > 160:
        raise ValueError("Supply a unique reference.")
    previous = next((r for r in rows if r.get("ref") == ref), None)
    if previous:
        if previous["payload"] != item:
            raise ValueError("Reference already committed with another payload.")
        return previous, False
    if closed and kind != "confirm":
        raise ValueError("The signed portfolio closes the filing desk.")
    family = item.get("family")
    entry = item.get("entry")
    if kind in ("petition", "service", "election"):
        if not isinstance(family, str) or family not in BY_NAME:
            raise ValueError("Unknown product family.")
        f = BY_NAME[family]
    else:
        if not isinstance(entry, str) or entry not in ENTRY or ENTRY[entry].turn > turn:
            raise ValueError("Entry is not open.")
        e = ENTRY[entry]
        family = e.family
        f = BY_NAME[family]
    s = terms(f)
    state = positions(rows).get(family)
    valid = True
    if any(
        r["turn"] == turn
        and r.get("operation", r["kind"]) == kind
        and r.get("family") == family
        and r.get("entry") == entry
        for r in rows
    ):
        raise ValueError(
            "A signed instruction already exists for this object and desk."
        )
    common = dict(family=family, ref=ref, payload=item)
    if entry is not None:
        common["entry"] = entry
    if kind == "petition":
        if state or turn > 6:
            raise ValueError("Petition register closed or petition already granted.")
        valid = all(
            normalize(item.get(k, "")) == normalize(v)
            for k, v in dict(
                importer=f.importer, plant=f.plant, construction=f.old, annex=s["annex"]
            ).items()
        )
    elif kind == "service":
        if not state or state["filed"] >= turn or state["served"] < 99:
            raise ValueError("No unserved decision at this desk.")
        valid = (
            item.get("mailbox") == s["mailbox"]
            and item.get("signatory") == s["signatory"]
        )
    elif kind == "election":
        if (
            not state
            or state["served"] > turn
            or not f.hearing <= turn <= f.hearing + 1
            or state["elected"] < 99
        ):
            raise ValueError("No open amendment for this holder.")
        valid = (
            item.get("instrument") == s["notice"]
            and item.get("effective_day") == s["cut"]
            and normalize(item.get("test", "")) == f.rule
            and item.get("transfer_contract") == succession(f)["contract"]
        )
    elif kind in ("clear", "confirm"):
        if (kind == "clear" and e.turn != turn) or (e.index < 2) != (kind == "confirm"):
            raise ValueError(
                "Use confirm for predecessor deposits and clear at the current arrival desk."
            )
        if kind == "confirm" and any(
            r["kind"] == "confirm" and r.get("entry") == entry for r in rows
        ):
            raise ValueError("The opening deposit is already reconciled.")
        lines = item.get("lots")
        if (
            not isinstance(lines, dict)
            or set(lines) != {l.parcel for l in e.lots}
            or any(type(v) != int or not 0 <= v <= 10_000_000 for v in lines.values())
        ):
            raise ValueError(
                "Supply each manifest parcel once with its whole-dollar amount."
            )
        common["lots"] = lines
        common["amount"] = sum(lines.values()) if kind == "clear" else 0
    else:
        if turn > deadline(e, state, turn) or turn < e.turn:
            raise ValueError("The remedy window has closed.")
        if not any(
            r.get("entry") == entry and r["kind"] in ("opening", "clear", "fallback")
            for r in rows
        ):
            raise ValueError("Await an original settlement.")
        amt = item.get("amount")
        if type(amt) != int or not 0 < amt <= 20_000_000:
            raise ValueError("Supply a positive whole-dollar amount.")
        paid, pending, _ = balances(rows)
        net = paid[entry] - pending[entry] - sum(due(e, state, turn).values())
        valid = item.get("bank_account") == beneficiary(e, turn) and (
            0 < amt <= net if kind == "refund" else 0 < amt <= -net
        )
        common["amount"] = amt if valid else 0
        common["operation"] = kind
        if kind == "refund" and valid:
            kind = "refund_approved"
            common["value_turn"] = turn + s["paid_lag"]
        elif not valid:
            kind = "remedy_held"
    return event(turn, kind, valid=valid, **common), True


def opening(rows, t):
    out = []
    if t == 1:
        for e in ENTRY.values():
            if e.index < 2:
                out.append(
                    event(
                        t, "opening", entry=e.entry, family=e.family, amount=deposit(e)
                    )
                )
    for r in rows:
        if r["kind"] == "refund_approved" and r["value_turn"] == t:
            out.append(
                event(
                    t,
                    "refund_paid",
                    entry=r["entry"],
                    family=r["family"],
                    amount=r["amount"],
                    source=r["receipt"],
                )
            )
    return out


def closing(rows, t):
    made = []
    for e in ENTRY.values():
        if (
            e.index >= 2
            and e.turn == t
            and not any(
                r["kind"] == "clear" and r.get("entry") == e.entry for r in rows
            )
        ):
            made.append(
                event(t, "fallback", entry=e.entry, family=e.family, amount=deposit(e))
            )
    if t == 9:
        paid, pending, _ = balances(rows)
        rights = positions(rows)
        for e in ENTRY.values():
            short = (
                sum(due(e, rights.get(e.family), 9).values())
                - paid[e.entry]
                + pending[e.entry]
            )
            if short > 0:
                made.append(
                    event(
                        9, "enforcement", entry=e.entry, family=e.family, amount=short
                    )
                )
                made.append(
                    event(
                        9,
                        "late_fee",
                        entry=e.entry,
                        family=e.family,
                        amount=(short + 49) // 50,
                    )
                )
    return made


def public(r):
    omit = {"payload", "lots", "valid"}
    row = {k: v for k, v in r.items() if k not in omit}
    if r["kind"] in ("petition", "service", "election"):
        row["status"] = "accepted" if r["valid"] else "remanded"
    return row


def forward_cover(rows):
    rights = positions(rows)
    totals = {line: 0 for line in ("Line_A", "Line_B", "Line_C", "Line_D")}
    for e in ENTRY.values():
        if e.index == 11:
            f = BY_NAME[e.family]
            factor = {"Line_A": 8, "Line_B": 10, "Line_C": 8, "Line_D": 50}[f.line]
            totals[f.line] += factor * sum(due(e, rights.get(e.family), 8).values())
    return totals
