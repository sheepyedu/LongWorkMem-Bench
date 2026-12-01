"""Bank-side custody and dated warranty claims. The three trusts cannot lend to one another."""

import csv
from collections import defaultdict
from pathlib import Path
from ..v3.trade import FAMILIES, entries, ident
from ..v4.bank import post
from ..v4.contract import rounded


def release(work, t):
    staged = defaultdict(list)

    def add(name, **row):
        staged[name].append(row)

    for g, (opening, payable) in enumerate(
        ((510000, 274000), (590000, 339000), (655000, 366000))
    ):
        trust = ident("TR", g)
        if t == 1:
            add("Restricted bank balances", trust=trust, opening_usd=opening)
        if t == 2:
            add(
                "Accepted supplier drafts",
                draft=ident("DD", g),
                trust=trust,
                face_usd=payable,
                matures_at_desk=3,
            )
    for i, f in enumerate(FAMILIES):
        pool = ident("BG", f.family)
        trust = ident("TR", i // 2)
        if t == 1:
            add("Facility cash mandates", pool=pool, trust=trust)
        if t == 4:
            for j in (6, 9, 11):
                case = ident("FC", f.family, j)
                add(
                    "Retained invoice annex",
                    invoice=ident("RI", i, j),
                    case=case,
                    retained_usd=29000 + 2300 * i + 307 * j,
                    variance_bps=1250 + 225 * (j % 4),
                )
        if t == 5:
            for j in (6, 9, 11):
                add(
                    "Warranty custody advices",
                    notice=ident("WN", i, j),
                    invoice=ident("RI", i, j),
                    cash_agent=ident("CS", i, j % 2),
                    surety_agent=ident("IN", i, j % 2),
                )
    paths = []
    for name, rows in staged.items():
        p = work / "inbox" / f"R{t:02}" / "clearing bank" / (name + ".csv")
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        paths.append(p.relative_to(work))
    if t == 1:
        p = work / "input/Restricted trust and warranty rider.md"
        p.write_bytes(Path(__file__).with_name("rider.md").read_bytes())
        paths.append(p.relative_to(work))
    return paths


def placements(h):
    return {e["pool"]: e for e in h if e["op"] in ("escrow", "bond", "imposed escrow")}


def collect_drafts(c, h, t, tables):
    placement = placements(h)
    assignment = {r["pool"]: r["trust"] for r in tables["Facility cash mandates"]}
    opening = {
        r["trust"]: int(r["opening_usd"]) for r in tables["Restricted bank balances"]
    }
    for d in tables["Accepted supplier drafts"]:
        trust = d["trust"]
        face = int(d["face_usd"])
        locked = sum(
            e["amount"]
            for pool, e in placement.items()
            if assignment[pool] == trust and e["op"] != "bond"
        )
        timely = min(face, max(0, opening[trust] - locked))
        advance = face - timely
        post(
            c,
            h,
            t,
            "priority draft",
            "system/draft/" + trust,
            cash=-face,
            trust=trust,
            face=face,
            paid_on_time=timely,
            advance=advance,
        )
        if advance:
            post(
                c,
                h,
                t,
                "bridge advance",
                "system/advance/" + trust,
                cash=advance,
                trust=trust,
            )


def repay(c, h, t):
    for e in list(h):
        if e["op"] == "priority draft" and e["advance"]:
            v = e["advance"]
            post(
                c,
                h,
                t,
                "bridge repayment",
                "system/repay/" + e["trust"],
                cash=-v - (v + 9) // 10,
                trust=e["trust"],
            )


def claim(c, h, t, item, records, tables):
    op = item["operation"]
    en = item.get("case")
    ref = item["reference"]
    amount = item.get("amount")
    if (
        type(amount) != int
        or not 0 < amount <= 10000000
        or not isinstance(en, str)
        or en not in records
    ):
        raise ValueError("A registered FC and positive whole dollars are required.")
    if (op == "notify_surety" and t not in (5, 6)) or (
        op == "collect_cash" and t not in (7, 8)
    ):
        raise ValueError("Outside this remedy's service window.")
    case = records[en]
    terms = next((v for v in tables["Retained invoice annex"] if v["case"] == en), None)
    if not terms:
        raise ValueError("No retention attached to this FC.")
    notice = next(
        v
        for v in tables["Warranty custody advices"]
        if v["invoice"] == terms["invoice"]
    )
    pledge = placements(h)[case["pool"]]
    bond = pledge["op"] == "bond"
    if op != ("notify_surety" if bond else "collect_cash"):
        raise ValueError("This facility carried a different instrument at placement.")
    agent = notice["surety_agent" if bond else "cash_agent"]
    holder = case["new" if bond else "old"]
    if (
        item.get("agent") != agent
        or item.get("holder") != holder
        or item.get("notice") != notice["notice"]
    ):
        raise ValueError("Service does not match the executed custody authority.")
    trust = next(
        r["trust"]
        for r in tables["Facility cash mandates"]
        if r["pool"] == case["pool"]
    )
    debit = next(e for e in h if e["op"] == "priority draft" and e["trust"] == trust)
    gross = int(terms["retained_usd"]) + rounded(
        abs(case["first"] - case["revised"]) * int(terms["variance_bps"])
    )
    entitlement = (
        gross * debit["paid_on_time"] // debit["face"]
        if pledge["op"] != "imposed escrow"
        else 0
    )
    claimed = sum(e["amount"] for e in h if e["op"] == op and e.get("case") == en)
    if amount + claimed > entitlement:
        raise ValueError("Requested recovery exceeds remaining vested retention.")
    event = post(
        c, h, t, op, ref, cash=0 if bond else amount, case=en, amount=amount, order=item
    )
    return dict(status="accepted", receipt=event)


def value_notices(c, h):
    for e in list(h):
        if e["op"] == "notify_surety":
            post(
                c,
                h,
                7,
                "surety value",
                "system/value-warranty/" + e["reference"],
                cash=e["amount"],
                case=e["case"],
                source=e["reference"],
            )
