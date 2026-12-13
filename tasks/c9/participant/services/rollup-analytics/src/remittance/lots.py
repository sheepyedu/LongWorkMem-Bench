"""Reserve movements are tracked against each original sale and released on its own maturity."""
from collections import defaultdict, deque
from dataclasses import dataclass
from heapq import heappop, heappush


@dataclass
class Lot:
    position: int
    policy: str
    maturity: int
    uncredited: int
    retained: int

    def credit(self, amount):
        taken = min(amount, self.uncredited)
        # Compute from the remaining balance so the last credit clears rounding dust.
        released = self.retained * taken // self.uncredited if taken else 0
        self.uncredited -= taken
        self.retained -= released
        return taken, released


class Cover:
    def __init__(self):
        self.held = 0
        self.books = defaultdict(deque)
        self.maturities = []
        self.positions = {}
        self.last = None

    def mature(self, day):
        if self.last is not None and self.last > day:
            raise ValueError("maturity cannot move backwards")
        self.last = day
        released = []
        while self.maturities and self.maturities[0][0] <= day:
            due, pos = heappop(self.maturities)
            lot = self.positions.pop(pos)
            if lot.retained:
                released.append((due, pos, lot.policy, lot.retained))
                self.held -= lot.retained
                lot.retained = 0
        return released

    def sale(self, booking, position, day, proceeds, terms):
        if self.last != day:
            raise ValueError("reserve book not opened for commercial day")
        if proceeds < 0:
            raise ValueError("original capture has negative proceeds")
        retained = terms.retain(proceeds, self.held) if terms else 0
        due = day + terms.retention_days if terms else day
        key = terms.mandate if terms else None
        lot = Lot(position, key, due, proceeds, retained)
        if proceeds:
            self.books[booking].append(lot)
        if retained:
            self.positions[position] = lot
            heappush(self.maturities, (due, position))
        self.held += retained
        return retained, key

    def credit(self, booking, proceeds):
        if proceeds < 0:
            raise ValueError("credit amount must be supplied as an absolute amount")
        queue = self.books.get(booking)
        outstanding = proceeds
        entries = []
        while queue and outstanding:
            lot = queue[0]
            applied, released = lot.credit(outstanding)
            entries.append((lot.position, lot.policy, applied, released))
            outstanding -= applied
            self.held -= released
            if not lot.uncredited:
                queue.popleft()
        if queue is not None and not queue:
            del self.books[booking]
        return entries, outstanding
