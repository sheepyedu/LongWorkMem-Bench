from dataclasses import dataclass
from .journal_source import Movement


def share(total, numerator, denominator):
    """Nearest whole atom, ties to even. Take differences between cumulative shares."""
    if not 0 <= numerator <= denominator or denominator <= 0:
        raise ValueError("face fraction outside the original consideration")
    quotient, remainder = divmod(total * numerator, denominator)
    if 2 * remainder > denominator or (2 * remainder == denominator and quotient % 2):
        quotient += 1
    return quotient


@dataclass
class IssuedFace:
    movement: Movement
    applied: int = 0

    @property
    def remaining(self):
        return self.movement.face_minor - self.applied

    def draw(self, face):
        if type(face) is not int or not 0 < face <= self.remaining:
            raise ValueError("draw exceeds the available original face")
        old = self.applied
        self.applied += face
        gross, fee = self.movement.economic_amount()
        def portion(amount):
            return (share(amount, self.applied, self.movement.face_minor)
                    - share(amount, old, self.movement.face_minor))
        return portion(gross), portion(fee)


class CreditFile:
    """Read original face and subsequent customer adjustments in filing order."""

    def __init__(self):
        from collections import defaultdict, deque
        self.available = defaultdict(deque)
        self.cells = {}
        self.allocations = []

    def accept(self, event):
        if event.transfer is None:
            return
        key = event.currency, event.market
        if key not in self.cells:
            self.cells[key] = {
                "offered_face": 0, "returned_face": 0, "drawn_face": 0,
                "unapplied_face": 0, "original_gross": 0, "original_fee": 0,
                "drawn_gross": 0, "drawn_fee": 0, "presented_gross": 0, "presented_fee": 0,
            }
        cell = self.cells[key]
        gross, fee = event.economic_amount()
        if event.transfer["class"] == "confirm":
            cell["offered_face"] += event.face_minor
            cell["original_gross"] += gross
            cell["original_fee"] += fee
            if event.face_minor:
                self.available[key].append(IssuedFace(event))
            return
        if event.transfer["class"] != "reverse":
            raise ValueError("unsupported posted movement in customer credit file")
        cell["returned_face"] += event.face_minor
        cell["presented_gross"] -= gross
        cell["presented_fee"] -= fee
        queue = self.available[key]
        credit = IssuedFace(event)
        while queue and credit.remaining:
            lot = queue[0]
            face = min(lot.remaining, credit.remaining)
            sold_gross, sold_fee = lot.draw(face)
            credited_gross, credited_fee = credit.draw(face)
            cell["drawn_face"] += face
            cell["drawn_gross"] += sold_gross
            cell["drawn_fee"] += sold_fee
            self.allocations.append({
                "purchase": lot.movement.trace, "credit": event.trace, "purchase_receipt": lot.movement.accepted,
                "credit_receipt": event.accepted, "currency": event.currency, "market": event.market, "face": face,
                "purchase_basis": lot.movement.transfer["basis"], "credit_basis": event.transfer["basis"],
                "cost_gross": sold_gross, "cost_fee": sold_fee,
                "credit_gross": -credited_gross, "credit_fee": -credited_fee,
            })
            if lot.remaining == 0:
                queue.popleft()
        if credit.remaining or event.face_minor == 0:
            rest = credit.remaining
            cell["unapplied_face"] += rest
            uncovered_gross, uncovered_fee = credit.draw(rest) if rest else (gross, fee)
            self.allocations.append({
                "purchase": None, "credit": event.trace, "purchase_receipt": None, "credit_receipt": event.accepted,
                "currency": event.currency, "market": event.market, "face": rest, "purchase_basis": None,
                "credit_basis": event.transfer["basis"], "cost_gross": 0, "cost_fee": 0,
                "credit_gross": -uncovered_gross, "credit_fee": -uncovered_fee,
            })

    def balances(self):
        return [{"currency": currency, "market": market, **cell,
                 "open_face": cell["offered_face"] - cell["drawn_face"],
                 "open_gross": cell["original_gross"] - cell["drawn_gross"],
                 "open_fee": cell["original_fee"] - cell["drawn_fee"]}
                for (currency, market), cell in sorted(self.cells.items())]
