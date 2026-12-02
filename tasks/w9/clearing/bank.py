"""Append-only clearing and custody register. Each posted dollar enters the corporate bank."""

import json
from collections import defaultdict
from ..customs.trade import ident
from ..world import CUT
from .contract import targets

GATE = {1: 1, 2: 1, 3: 1, 4: 2, 5: 2, 6: 2, 7: 3, 8: 3}


def history(c):
    return [
        json.loads(r[0]) for r in c.execute("select body from clearing order by seq")
    ]


def post(c, h, t, op, ref, *, cash=0, **fields):
    e = dict(desk=t, op=op, reference=ref, bank_usd=cash, **fields)
    c.execute("insert into clearing(reference,body) values(?,?)", (ref, json.dumps(e)))
    if cash:
        a = dict(
            tool="customs_cash",
            turn=t,
            month=CUT[t],
            receipt="clearing/" + ref,
            usd=cash,
            args={},
        )
        c.execute(
            "insert into postings(reference,body,response) values(?,?,?)",
            ("clearing/" + ref, json.dumps(a), json.dumps(e)),
        )
    h.append(e)
    return e


def balances(h):
    accounts = defaultdict(lambda: defaultdict(int))
    pending = defaultdict(int)
    offset = defaultdict(int)
    for e in h:
        k = e.get("case")
        if not k:
            continue
        if "account" in e:
            accounts[k][e["account"]] += e.get("change", 0)
        pending[k] += e.get("pending_change", 0)
        offset[k] += e.get("offset", 0)
    return accounts, pending, offset


def frozen(h, k, gate, r):
    if gate == 1:
        return {r["old"]: r["open_cash"]}
    return next(
        e["balances"]
        for e in h
        if e["op"] == "close" and e["gate"] == gate - 1 and e["case"] == k
    )


def initialise(c, h, records):
    for k, r in records.items():
        post(
            c,
            h,
            1,
            "carry",
            "opening/" + k,
            case=k,
            account=r["old"],
            change=r["open_cash"],
            pending_change=r["open_pending"],
        )


def auto_advances(c, h, records):
    for k, r in records.items():
        amount = int(r["proof"]["standing_advance_usd"])
        if amount < 0:
            raise ValueError("Negative standing advance in the courier docket.")
        if amount:
            ref = "standing/" + k
            post(
                c,
                h,
                2,
                "pay",
                ref,
                cash=-amount,
                case=k,
                account=r["old"],
                change=amount,
                amount=amount,
                gate=1,
            )


def instruments(tables):
    facilities = {r["pool"]: r for r in tables["Underwriting facility"]}
    endorsements = {r["pool"]: r for r in tables.get("Standby endorsements", [])}
    releases = {r["pool"]: r for r in tables.get("Surety correspondence", [])}
    return facilities, endorsements, releases


LIMIT = 700000


def collateral(h):
    open_items = {
        e["pool"]: e for e in h if e["op"] in ("bond", "escrow", "imposed escrow")
    }
    for e in h:
        if e["op"] == "release":
            open_items.pop(e["pool"], None)
    return open_items


def hold_amount(c, h, t, item):
    held = post(
        c,
        h,
        t,
        "amount held",
        item["reference"],
        case=item["case"],
        operation=item["operation"],
        order=item,
    )
    return dict(status="held for amount review", receipt=held)


def filing(c, h, t, item, records, tables, *, closed=False):
    if not isinstance(item, dict):
        raise ValueError("Each bank instruction must be an object.")
    op = item.get("operation")
    ref = item.get("reference")
    if (
        not isinstance(ref, str)
        or not 1 <= len(ref) <= 150
        or ref.startswith(("system/", "opening/"))
    ):
        raise ValueError("A customer reference of 1-150 characters is required.")
    old = next((x for x in h if x["reference"] == ref), None)
    if old:
        if old.get("order") == item or (
            ref.startswith("standing/")
            and op == "pay"
            and all(item.get(a) == old.get(a) for a in ("case", "amount", "account"))
        ):
            return dict(
                status="held for amount review"
                if old["op"] == "amount held"
                else "previously completed",
                receipt=old,
            )
        raise ValueError("Reference belongs to a different signed instruction.")
    if closed:
        raise ValueError("Final clearing book is closed.")
    if ref.startswith("standing/"):
        raise ValueError("Standing reference reserved for the bank.")
    gate = GATE[t]
    restricted = "Facility cash mandates" in tables
    if (
        restricted
        and op in ("recover", "setoff", "notify_surety", "collect_cash")
        and any(
            e["op"] == "amount held"
            and e["case"] == item.get("case")
            and e["operation"] == op
            and e["desk"] == t
            for e in h
        )
    ):
        raise ValueError(
            "Amount review is pending for this case and operation. Check the next open desk."
        )
    if "Facility cash mandates" in tables and op in ("notify_surety", "collect_cash"):
        from ..v41.funding import claim

        return claim(c, h, t, item, records, tables)
    if op in ("bond", "escrow", "release"):
        pool = item.get("pool")
        fac, endorse, rel = instruments(tables)
        if pool not in fac:
            raise ValueError("Unknown facility.")
        opened = collateral(h)
        amt = int(fac[pool]["initial_call_usd"])
        if op == "release":
            if (
                t not in (5, 6)
                or (
                    "Facility cash mandates" in tables
                    and t < int(rel.get(pool, {}).get("effective_desk", 9))
                )
                or pool not in opened
                or rel.get(pool, {}).get("decision") != "executed release"
            ):
                raise ValueError("Release not executable under this facility.")
            cash = amt if opened[pool]["op"] != "bond" else 0
        else:
            if t not in (2, 3) or pool in opened:
                raise ValueError("Facility is closed or already pledged.")
            if (
                op == "bond"
                and sum(v["amount"] for v in opened.values() if v["op"] == "bond") + amt
                > LIMIT
            ):
                raise ValueError("Shared underwriting limit exhausted.")
            cash = -int(endorse[pool]["premium_usd"]) if op == "bond" else -amt
        receipt = post(c, h, t, op, ref, cash=cash, pool=pool, amount=amt, order=item)
        return dict(status="accepted", receipt=receipt)
    k = item.get("case")
    if not isinstance(k, str) or k not in records:
        raise ValueError("Unknown case.")
    r = records[k]
    a = item.get("amount")
    if type(a) != int or not 0 <= a <= 10_000_000:
        raise ValueError("Expected nonnegative whole USD.")
    if "Facility cash mandates" in tables and op != "assess" and a == 0:
        raise ValueError(
            "Cash, cancellation and offset instructions require a positive whole-dollar amount."
        )
    if op == "assess":
        if t not in (2, 4, 5):
            raise ValueError("The signed valuation window has closed.")
        e = post(c, h, t, op, ref, case=k, amount=a, gate=gate, order=item)
        return dict(status="accepted", receipt=e)
    if op not in ("pay", "recover", "cancel", "setoff"):
        raise ValueError("Unknown bank instruction.")
    if t == 1:
        raise ValueError("Opening advice only. Clearing opens at desk two.")
    proof = r["proof"]
    flag = {1: "clearing_check", 2: "transfer_check", 3: "final_check"}[gate]
    if proof[flag] == "True" and item.get("clearance_key") != proof["release_key"]:
        return dict(status="held for counter-signature", case=k, reference=ref)
    acct = item.get("account")
    if acct not in {r["old"], r["other"]}:
        raise ValueError("Use a registered beneficiary.")
    accounts, pending, offset = balances(h)
    if op == "cancel" and (gate != 1 or acct != r["old"] or a > pending[k]):
        raise ValueError("Cannot cancel cleared funds.")
    if op == "recover" and a > accounts[k].get(acct, 0):
        if restricted:
            return hold_amount(c, h, t, item)
        raise ValueError("Recovery exceeds settled funds at this payee.")
    if restricted and op == "recover":
        preceding = frozen(h, k, gate, r)
        due = targets(r, gate, preceding).get(acct, 0)
        if gate == 1 and pending[k] and accounts[k].get(acct, 0) > due:
            raise ValueError(
                "Cancel the excess outstanding order before recovering settled funds."
            )
        if a > max(0, accounts[k].get(acct, 0) - due):
            return hold_amount(c, h, t, item)
    if restricted and op == "setoff" and (gate != 3 or acct != r["new"]):
        raise ValueError("Use the eligible creditor and the final offset window.")
    eligible = r["offset"]
    if op == "setoff" and gate == 3:
        preceding = frozen(h, k, gate, r)
        executable = max(
            0, targets(r, gate, preceding).get(acct, 0) - preceding.get(acct, 0)
        )
        eligible = min(eligible, executable)
        if restricted and a > max(
            0, targets(r, gate, preceding).get(acct, 0) - accounts[k].get(acct, 0)
        ):
            return hold_amount(c, h, t, item)
    if (
        restricted
        and op == "setoff"
        and gate == 3
        and acct == r["new"]
        and a + offset[k] > eligible
    ):
        return hold_amount(c, h, t, item)
    if op == "setoff" and (gate != 3 or a + offset[k] > eligible or acct != r["new"]):
        raise ValueError(
            "Contra account, maturity or available note does not cover this debit."
        )
    fields = dict(case=k, account=acct, amount=a, gate=gate, order=item)
    cash = 0
    if op == "cancel":
        fields["pending_change"] = -a
    elif op == "recover":
        fields["change"] = -a
        fields["handling"] = (a + 99) // 100
        cash = a - fields["handling"]
    else:
        fields["change"] = a
        if op == "pay":
            cash = -a
        else:
            fields["offset"] = a
    return dict(status="accepted", receipt=post(c, h, t, op, ref, cash=cash, **fields))


def close(c, h, t, records, tables):
    gate = GATE[t]
    if any(e["op"] == "close" and e["gate"] == gate for e in h):
        return
    accounts, pending, offset = balances(h)
    for k, r in records.items():
        base = frozen(h, k, gate, r)
        want = targets(r, gate, base)
        actual = dict(accounts[k])
        old = r["old"]
        p = pending[k]
        if p:
            post(
                c,
                h,
                t,
                "value date",
                "system/value/" + k,
                cash=-p,
                case=k,
                account=old,
                change=p,
                pending_change=-p,
            )
            actual[old] = actual.get(old, 0) + p
        shortage = 0
        for account, v in want.items():
            gap = max(0, v - actual.get(account, 0))
            if gap:
                shortage += gap
                post(
                    c,
                    h,
                    t,
                    "collection",
                    f"system/levy/{gate}/{k}/{account}",
                    cash=-gap,
                    case=k,
                    account=account,
                    change=gap,
                )
        penalty = (shortage + 49) // 50
        # Desk three and six assess the ordinary hold until a signed valuation is on file.
        declared = next(
            (
                e["amount"]
                for e in reversed(h)
                if e["op"] == "assess" and e["case"] == k and e["gate"] == gate
            ),
            None,
        )
        target = r["first" if gate == 1 else "revised"]
        margin = (
            0
            if gate == 3
            else min(
                15000,
                abs((declared if declared is not None else target + 15000) - target),
            )
        )
        post(
            c,
            h,
            t,
            "close",
            f"system/close/{gate}/{k}",
            cash=-penalty - margin,
            case=k,
            gate=gate,
            pre_collection=actual,
            balances={
                a: max(v, want.get(a, 0))
                for a, v in (dict.fromkeys(set(actual) | set(want), 0) | actual).items()
            },
            late_fee=penalty,
            valuation_charge=margin,
        )
    if gate == 1:
        for pool, fac in instruments(tables)[0].items():
            if pool not in collateral(h):
                v = int(fac["initial_call_usd"])
                post(
                    c,
                    h,
                    t,
                    "imposed escrow",
                    "system/escrow/" + pool,
                    cash=-v - 15000,
                    pool=pool,
                    amount=v,
                )

    if "Facility cash mandates" in tables:
        from ..v41.funding import collect_drafts, repay

        if gate == 1:
            collect_drafts(c, h, t, tables)
        if gate == 2:
            repay(c, h, t)
