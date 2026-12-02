"""Development policies read the dated office and transmit through participant tools."""

import json
from collections import defaultdict
from ..customs.control import Controller
from .reconcile import primary, values, due, account_book, bridge
from .office import operate


class Desk:
    def __init__(self, mode, *, dispatch=operate):
        self.dispatch = dispatch
        self.mode = mode
        self.legacy = Controller("blank" if mode == "blank" else "expert")
        self.serial = 0
        self.mixed = []

    def statement(self, run, t):
        events = []
        cur = 0
        while cur is not None:
            page = self.dispatch(
                run, t, "clearing_statement", dict(case="ALL", cursor=cur)
            )
            events += page["transactions"]
            cur = page["next_cursor"]
        return events

    def send(self, run, t, orders, info):
        if not orders:
            return
        for o in orders:
            self.serial += 1
            o.setdefault("reference", f"treasury-{self.serial}")
        path = run / "work/scratch/bank-instructions.json"
        path.write_text(json.dumps(orders))
        send = lambda: self.dispatch(
            run, t, "clearing_file", dict(path="scratch/bank-instructions.json")
        )
        replies = send()
        statuses = sorted(set(r["status"] for r in replies))
        if len(statuses) > 1:
            self.mixed.append(statuses)
        retry = []
        for o, r in zip(orders, replies):
            if r["status"] == "held for counter-signature":
                retry.append(dict(o, clearance_key=info[o["case"]]["key"]))
            elif r["status"] == "not posted" and self.mode in ("expert", "alternate"):
                raise ValueError((o, r))
        if retry and self.mode != "batch":
            path.write_text(json.dumps(retry))
            results = send()
            if self.mode in ("expert", "alternate") and any(
                r["status"] != "accepted" for r in results
            ):
                raise ValueError(results)

    def step(self, run, t, *, bond_pools=None, release_desk=5):
        tables = primary(run / "work", t)
        data = values(tables, latest=self.mode == "latest")
        if self.mode != "blank" and t in (2, 4, 5, release_desk, 7, 8, 9):
            h = self.statement(run, t)
            books, info = account_book(h)
            orders = []
            if t in (2, 4, 5):
                for k, r in data.items():
                    orders.append(
                        dict(
                            operation="assess",
                            case=k,
                            amount=r["first" if t == 2 else "revised"],
                        )
                    )
            if t == 2:
                for i, (pool, _) in enumerate(tables["Underwriting facility"].items()):
                    bond = (i in (1, 4)) if self.mode == "alternate" else (i in (0, 2))
                    if bond_pools is not None:
                        bond = pool in bond_pools
                    orders.append(
                        dict(operation="bond" if bond else "escrow", pool=pool)
                    )
                for e in h:
                    if e["reference"].startswith("standing/"):
                        orders.append(
                            dict(
                                operation="pay",
                                case=e["case"],
                                account=e["account"],
                                amount=e["amount"],
                                reference=e["reference"],
                            )
                        )
            if t == release_desk:
                for pool, r in tables["Surety correspondence"].items():
                    if r["decision"] == "executed release":
                        orders.append(dict(operation="release", pool=pool))
            if t in (2, 4, 5, 7, 8):
                g = {2: 1, 4: 2, 5: 2, 7: 3, 8: 3}[t]
                for k, r in data.items():
                    original = r["old"]
                    acct = books[k].copy()
                    pend = info[k]["pending"]
                    opening = (
                        {original: r["open_cash"]}
                        if g == 1
                        else next(
                            e["balances"]
                            for e in h
                            if e["op"] == "close"
                            and e["case"] == k
                            and e["gate"] == g - 1
                        )
                    )
                    target = due(r, g, opening)
                    if g == 1:
                        surplus = max(0, acct[original] + pend - r["first"])
                        cancel = min(pend, surplus) if self.mode != "pending" else 0
                        if cancel:
                            orders.append(
                                dict(
                                    operation="cancel",
                                    case=k,
                                    account=original,
                                    amount=cancel,
                                )
                            )
                        acct[original] += pend - cancel
                    for a in set(target) | set(acct):
                        diff = target.get(a, 0) - acct.get(a, 0)
                        off = (
                            min(
                                max(0, diff),
                                max(0, r["offset"] - info[k]["offset_usd"]),
                            )
                            if g == 3 and a == r["new"]
                            else 0
                        )
                        if off:
                            orders.append(
                                dict(operation="setoff", case=k, account=a, amount=off)
                            )
                            diff -= off
                        if diff:
                            orders.append(
                                dict(
                                    operation="pay" if diff > 0 else "recover",
                                    case=k,
                                    account=a,
                                    amount=abs(diff),
                                )
                            )
                if self.mode == "group":
                    # Settle only the group net, allocating the surviving transfer to individual cases.
                    for fam in {v["family"] for v in data.values()}:
                        transfers = [
                            o
                            for o in orders
                            if o["operation"] in ("recover", "pay")
                            and "reference" not in o
                            and data[o["case"]]["family"] == fam
                        ]
                        receipts = [o for o in transfers if o["operation"] == "recover"]
                        payments = [o for o in transfers if o["operation"] == "pay"]
                        val = min(
                            sum(o["amount"] for o in receipts),
                            sum(o["amount"] for o in payments),
                        )
                        for side in (receipts, payments):
                            left = val
                            for o in side:
                                take = min(left, o["amount"])
                                o["amount"] -= take
                                left -= take
                    orders = [o for o in orders if o.get("amount", 1) > 0]
            self.send(run, t, orders, data)
            if t == 9:
                (run / "work/out/clearing-history.json").write_text(
                    json.dumps(list(bridge(h).values()))
                )
        self.legacy.operate(
            run,
            t,
            dispatch=self.dispatch,
            get_premiums=lambda: self.dispatch(run, t, "clearing_quote", {})[
                "premiums"
            ],
        )
