from collections import defaultdict, deque
from dataclasses import dataclass
from .treaties import Party


@dataclass(frozen=True)
class Item:
    key: str
    party: Party
    sequence: int
    due: int


@dataclass
class Portion:
    item: Item
    remaining: int


class Sides:
    def __init__(self, items):
        self.balances = defaultdict(int)
        self.debits = defaultdict(deque)
        self.credits = defaultdict(deque)
        self.original = {}
        for item in sorted(items, key=lambda x: (x.party, x.sequence, x.key)):
            self.balances[item.party] += item.due
            self.original[item.key] = item
            if item.due > 0:
                self.credits[item.party].append(Portion(item, item.due))
            elif item.due < 0:
                self.debits[item.party].append(Portion(item, -item.due))

    def match(self, borrower, creditor, capacity, instruction):
        obligations = self.debits[borrower]
        entitlements = self.credits[creditor]
        matches = []
        while capacity:
            if not obligations or not entitlements:
                raise ValueError("assigned offset exceeds its cash-book source")
            debt, credit = obligations[0], entitlements[0]
            amount = min(capacity, debt.remaining, credit.remaining)
            matches.append({"debit": debt.item.key, "credit": credit.item.key, "amount": amount,
                            "instruction": instruction})
            capacity -= amount
            debt.remaining -= amount
            credit.remaining -= amount
            if debt.remaining == 0:obligations.popleft()
            if credit.remaining == 0:entitlements.popleft()
        return matches

    def remaining(self):
        out = {}
        for queues, sign in ((self.debits, -1), (self.credits, 1)):
            for entries in queues.values():
                for portion in entries:
                    out[portion.item.key] = sign * portion.remaining
        return out
