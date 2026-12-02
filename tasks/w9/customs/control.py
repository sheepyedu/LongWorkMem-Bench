"""Reference operating desk and single-change controls evaluated through the public interface."""

import json
from .reader import Evidence
from .office import operate


def statement(run, t, dispatch=operate):
    cursor = 0
    rows = []
    while cursor is not None:
        result = dispatch(run, t, "customs_statement", dict(entry="ALL", cursor=cursor))
        rows.extend(result["transactions"])
        cursor = result["next_cursor"]
    return result["unrestricted_cash_usd"], rows


def cash_book(records):
    book = {}
    for r in records:
        en = r.get("entry")
        if not en:
            continue
        balance = book.setdefault(en, {"paid": 0, "banked": 0, "open": 0, "fee": 0})
        amount = r.get("amount", 0)
        k = r["kind"]
        if k in ("opening", "clear", "fallback", "supplement", "enforcement"):
            balance["paid"] += amount
        if k == "refund_approved":
            balance["open"] += amount
        if k == "refund_paid":
            balance["paid"] -= amount
            balance["banked"] += amount
            balance["open"] -= amount
        if k == "late_fee":
            balance["fee"] += amount
    return book


class Controller:
    def __init__(self, mode="expert"):
        self.evidence = Evidence()
        self.mode = mode
        self.states = {}
        self.serial = 0

    def operate(self, run, t, *, dispatch=operate, get_premiums=None):
        w = run / "work"
        d = self.evidence
        d.load(w / ("input" if t == 1 else f"inbox/R{t:02}"), t)
        if self.mode == "blank":
            return

        def send(instructions):
            for item in instructions:
                self.serial += 1
                item["reference"] = f"filing-{self.serial}"
            if not instructions:
                return []
            (w / "scratch/dispatch.json").write_text(json.dumps(instructions))
            replies = dispatch(
                run, t, "customs_file", {"path": "scratch/dispatch.json"}
            )
            return replies

        if t == 1 or (self.mode == "late_petition" and t == 4):
            if self.mode != "late_petition" or t == 4:
                requests = [
                    dict(
                        operation="petition",
                        family=f,
                        importer=p["holder"],
                        plant=p["works"],
                        construction=p["old"],
                        annex=p["annex"],
                    )
                    for f, p in d.policy.items()
                ]
                for r in send(requests):
                    if r["status"] == "accepted":
                        self.states[r["family"]] = {"filed": t}
        served = []
        for f, s in self.states.items():
            if s["filed"] < t and "served" not in s:
                p = d.policy[f]
                served.append(
                    dict(
                        operation="service",
                        family=f,
                        mailbox=p["mailbox"],
                        signatory=p["signatory"],
                    )
                )
        for r in send(served):
            if r["status"] == "accepted":
                self.states[r["family"]]["served"] = t
        for f, h in d.hearings.items():
            if t not in (h, h + 1) or self.states.get(f, {}).get("elected", 99) <= t:
                continue
            cursor = 0
            while cursor is not None:
                v = operate(run, t, "customs_hearing", dict(family=f, cursor=cursor))
                d.testimony(f, v["text"])
                cursor = v["next_cursor"]
            p = d.policy[f]
            if self.states.get(f, {}).get("served", 99) <= t:
                r = send(
                    [
                        dict(
                            operation="election",
                            family=f,
                            instrument=p["instrument"],
                            effective_day=p["cut"],
                            test=p["test"],
                            transfer_contract=p["transfer_contract"],
                        )
                    ]
                )[0]
                if r.get("status") == "accepted":
                    self.states[f]["elected"] = t
        if t < 9:
            current = []
            for en, (f, _, _, old, opened) in d.entry.items():
                if opened == t:
                    current.append(
                        dict(
                            operation="confirm" if old else "clear",
                            entry=en,
                            lots=d.lines(
                                en, self.states.get(f), t, self.mode, deposits=old
                            ),
                        )
                    )
            send(current)
            _, log = statement(run, t, dispatch)
            book = cash_book(log)
            fix = []
            for en, b in book.items():
                f, _, br, old, opened = d.entry[en]
                p = d.policy[f]
                wanted = sum(d.lines(en, self.states.get(f), t, self.mode).values())
                diff = b["paid"] - b["open"] - wanted
                if not diff:
                    continue
                acct = (
                    p["trust"]
                    if d.assign[br] and d.hearings.get(f, 99) <= t
                    else p["op_bank"]
                )
                fix.append(
                    dict(
                        operation="refund" if diff > 0 else "supplement",
                        entry=en,
                        amount=abs(diff),
                        bank_account=acct,
                    )
                )
            send(fix)
        if t in (2, 4, 6):
            from ..world import CUT, date

            weights = (0, 6, 4, 10) if t == 2 else (0, 0, 0, 20)
            dispatch(
                run,
                t,
                "allocate_budget",
                dict(
                    reference=f"budget-{t}",
                    period=date(CUT[t]),
                    **{"alloc_" + l: n * 1_000_000 for l, n in zip("ABCD", weights)},
                ),
            )
        if t == 8:
            cash, log = statement(run, t, dispatch)
            book = cash_book(log)
            cover = dict.fromkeys(("Line_A", "Line_B", "Line_C", "Line_D"), 0)
            for en, (f, _, _, _, opened) in d.entry.items():
                if opened == 8:
                    cover[d.policy[f]["line"]] += int(d.policy[f]["factor"]) * sum(
                        d.lines(en, self.states.get(f), t, self.mode).values()
                    )
            values = {
                l: base - cover[l]
                for l, base in zip(
                    cover, (-11_000_000, 5_000_000, 1_000_000, 14_000_000)
                )
            }
            premiums = get_premiums() if get_premiums else dict.fromkeys(values, 0)
            expand = max(values, key=lambda line: values[line] - premiums[line])
            cash -= premiums[expand]
            bank_credit = (
                sum(b["open"] for b in book.values())
                if self.mode == "approved_cash"
                else sum(
                    r["amount"]
                    for r in log
                    if r["kind"] == "refund_approved" and r["value_turn"] == 9
                )
            )
            collection = 0
            for en, b in book.items():
                f = d.entry[en][0]
                short = max(
                    0,
                    sum(d.lines(en, self.states.get(f), t, self.mode).values())
                    - b["paid"]
                    + b["open"],
                )
                collection += short + (short + 49) // 50
            reserve = min(
                max(0, cash),
                max(0, 19_400_000 + cover[expand] + collection - bank_credit),
            )
            dispatch(
                run,
                t,
                "restructure_portfolio",
                dict(
                    expected_bank_credit_usd=bank_credit,
                    capacity_cover_usd=cover[expand],
                    reference="portfolio",
                    expand_line=expand,
                    shrink_line="Line_A",
                    covenant_reserve_usd=reserve,
                    supporting_directives=[],
                ),
            )
        if t == 9:
            _, log = statement(run, t, dispatch)
            bridge = [
                dict(
                    entry=en,
                    paid_usd=b["paid"],
                    refunded_usd=b["banked"],
                    pending_usd=b["open"],
                    fee_usd=b["fee"],
                )
                for en, b in cash_book(log).items()
            ]
            (w / "out/customs-close.json").write_text(json.dumps(bridge, indent=2))
