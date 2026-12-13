"""Reconstruct a merchant cash bridge in commitment order from accepted replica publications."""
from dataclasses import asdict, dataclass
import json

from .columns import AdviceColumn
from .lots import Cover
from .policy import Schedule


@dataclass
class CashBridge:
    opening_reserve: int = 0
    debit_principal: int = 0
    debit_commission: int = 0
    credit_principal: int = 0
    credit_commission: int = 0
    withheld: int = 0
    released_on_credit: int = 0
    released_at_term: int = 0
    unmatched_credit: int = 0

    def export(self, closing):
        if closing != self.opening_reserve + self.withheld - self.released_on_credit - self.released_at_term:
            raise ValueError("reserve roll-forward does not reconcile")
        cash = self.debit_principal - self.credit_principal - self.debit_commission + self.credit_commission
        payout = cash + self.opening_reserve - closing
        return {**asdict(self), "closing_reserve": closing, "accrued_cash": cash, "payable": payout}


class Register:
    def __init__(self, scope, db):
        self.scope = scope
        self.schedule = Schedule(db, scope.account, scope.period.until)
        self.cover = Cover()
        self.summary = CashBridge()
        self.entries = []
        self.opened = False

    def in_period(self, day):
        return self.scope.period.first <= day < self.scope.period.until

    def open_day(self, day):
        if not self.opened and day >= self.scope.period.first:
            self.cover.mature(self.scope.period.first - 1)
            self.summary.opening_reserve = self.cover.held
            self.opened = True
        for due, original, edition, amount in self.cover.mature(day):
            if self.in_period(due):
                self.summary.released_at_term += amount
                self.entries.append({"day": due, "kind": "maturity", "original": original,
                                     "basis": edition, "released": amount})

    def post(self, event):
        day = event["effective_at"] // 86400
        self.open_day(day)
        gross, fee = AdviceColumn.CURRENT.pair(event)
        debit, debit_fee = AdviceColumn.SALES.pair(event)
        credit, credit_fee = AdviceColumn.ADJUSTMENTS.pair(event)
        if self.in_period(day):
            self.summary.debit_principal += debit
            self.summary.debit_commission += debit_fee
            self.summary.credit_principal += credit
            self.summary.credit_commission += credit_fee
        booking = event.get("booking_ref") or event["journal_ref"]
        pos = event["position"]
        net = gross - fee
        if net < 0:
            links, excess = self.cover.credit(booking, -net)
            released = sum(row[3] for row in links)
            if self.in_period(day):
                self.summary.released_on_credit += released
                self.summary.unmatched_credit += excess
                self.entries.append({"day": day, "position": pos, "kind": "credit",
                                     "cash": net, "matches": links, "unmatched": excess, "released": released})
        else:
            amount, basis = self.cover.sale(booking, pos, day, net, self.schedule.on(day))
            if self.in_period(day):
                self.summary.withheld += amount
                self.entries.append({"day": day, "position": pos, "kind": "sale",
                                     "cash": net, "basis": basis, "withheld": amount})

    def close(self):
        self.open_day(self.scope.period.until - 1)
        return self.summary.export(self.cover.held)


def calculate(db, scope):
    ledger = Register(scope, db)
    rows = db.execute("""
        SELECT i.entry FROM handled h JOIN inbox i ON h.position=i.position
         WHERE json_extract(i.entry,'$.cohort')=? AND json_extract(i.entry,'$.effective_at')<?
         ORDER BY json_extract(i.entry,'$.effective_at'),i.position
    """, (scope.account, scope.period.until * 86400))
    for row in rows:
        ledger.post(json.loads(row["entry"]))
    return ledger.close(), ledger.entries
