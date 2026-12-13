"""A value-dated treasury enquiry follows the nominated bank statement's actual predecessor chain."""
from dataclasses import dataclass
import json

from bankbook.calendar import day
from correspondence.advice import digest, label
from platform_runtime.httpd import Conflict
from .daybook import Daybook, Interval, Movement


@dataclass(frozen=True)
class BankHistory:
    statements: tuple
    movements: tuple

    @classmethod
    def load(cls, db, number):
        seen = set()
        history = []
        while number is not None:
            if number in seen:
                raise Conflict("circular bank statement chain")
            seen.add(number)
            row = db.execute("""
                SELECT s.*,c.proof FROM bank_statement s
                LEFT JOIN bank_close c ON c.statement=s.number WHERE s.number=?
            """, (number,)).fetchone()
            if row is None or row["proof"] is None:
                raise Conflict("liquidity position requires a closed bank statement")
            if history:
                successor = history[-1]
                if (row["route"], row["currency"], row["closing"]) != (
                        successor["route"], successor["currency"], successor["opening"]):
                    raise Conflict("basis chain changes clearing account or opening balance")
                if row["period_end"] >= successor["period_start"]:
                    raise Conflict("basis chain contains overlapping statements")
            history.append(row)
            number = row["previous"]
        history.reverse()
        movements = []
        for statement in history:
            balance = statement["opening"]
            rows = db.execute("SELECT body FROM bank_line WHERE statement=? ORDER BY ordinal", (statement["number"],))
            for row in rows:
                entry = json.loads(row[0])
                move = Movement.read(entry)
                balance -= move.amount
                if balance != entry["balance"]:
                    raise Conflict("filed bank movement differs from its running balance")
                movements.append(move)
            if balance != statement["closing"]:
                raise Conflict("value position cannot substantiate the booked close")
        return cls(tuple(history), tuple(movements))

    def project(self, period):
        oldest, latest = self.statements[0], self.statements[-1]
        if period.first < day(oldest["period_start"]).toordinal():
            raise ValueError("no opening book balance for that period")
        book = Daybook(oldest["opening"], self.movements)
        report = book.project(period)
        bridge = book.cutoff_bridge(period.last)
        if report["closing"]["available"] - report["closing"]["booked"] != bridge["available_less_booked"]:
            raise Conflict("the two bank balances have no matching timing bridge")
        return {"basis": latest["number"], "bank_close": latest["proof"], "route": latest["route"],
                "currency": latest["currency"], **report, "cutoff": bridge}


def liquidity(store, request):
    number = label(request["statement"], "statement number")
    period = Interval.read(request["from"], request["through"])
    db = store.connect()
    db.execute("BEGIN")
    try:
        report = BankHistory.load(db, number).project(period)
        return {**report, "seal": digest(report)}
    finally:
        db.rollback()


ROUTES = {"/v1/value-position": liquidity}
