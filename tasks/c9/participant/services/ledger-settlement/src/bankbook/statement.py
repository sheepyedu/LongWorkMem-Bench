"""Import the bank's signed sequence, independently of the internal cash releases."""
from dataclasses import dataclass
import json
from correspondence.advice import digest, integer, label, packed
from platform_runtime.httpd import Conflict
from .calendar import day


from .bank_line import cents, BankLine


@dataclass(frozen=True)
class Statement:
    number: str
    route: str
    currency: str
    period_start: str
    period_end: str
    previous: str | None
    opening: int
    closing: int
    lines: tuple

    @classmethod
    def read(cls, data):
        start, end = day(data["from"]),day(data["through"])
        if start>end:
            raise ValueError("statement ends before it begins")
        number=label(data["number"],"statement number")
        prior=data.get("previous")
        if prior is not None:
            prior=label(prior,"preceding statement")
            if prior==number:raise ValueError("statement cannot precede itself")
        rows=data["lines"]
        if not isinstance(rows,list):
            raise ValueError("bank lines must form an ordered list")
        parsed=tuple(BankLine.read(row) for row in rows)
        if len({line.entry for line in parsed})!=len(parsed):
            raise ValueError("duplicate bank entry on one statement")
        opening,closing=cents(data["opening"]),cents(data["closing"])
        running=opening
        previous_date=start.isoformat()
        for row in parsed:
            if not previous_date<=row.booked<=end.isoformat():
                raise ValueError("bank booking date is outside statement sequence")
            running-=row.amount
            if running!=row.balance:
                raise ValueError("running balance disagrees at "+row.entry)
            previous_date=row.booked
        if running!=closing:
            raise ValueError("closing balance disagrees with bank entries")
        return cls(number,label(data["route"],"clearing account"),label(data["currency"],"cash currency"),
                   start.isoformat(),end.isoformat(),prior,opening,closing,parsed)

    def document(self):
        return {"number":self.number,"route":self.route,"currency":self.currency,"from":self.period_start,
                "through":self.period_end,"previous":self.previous,"opening":self.opening,
                "closing":self.closing,"lines":[v.document() for v in self.lines]}


def import_statement(store, request):
    statement=Statement.read(request)
    with store.write() as db:
        return book(db,statement)


def book(db, statement):
    signature=digest(statement.document())
    result={"statement":statement.number,"digest":signature,"opening":statement.opening,
            "closing":statement.closing,"entries":len(statement.lines)}
    old=db.execute("SELECT digest FROM bank_statement WHERE number=?",(statement.number,)).fetchone()
    if old:
        if old["digest"]!=signature:raise Conflict("statement number is already bound to other amounts")
        return result
    last=db.execute("SELECT number,closing,period_end FROM bank_statement WHERE route=? AND currency=? "
                    "ORDER BY period_end DESC LIMIT 1",(statement.route,statement.currency)).fetchone()
    if last:
        if (statement.previous!=last["number"] or statement.opening!=last["closing"]
                or statement.period_start<=last["period_end"]):
            raise Conflict("bank statement does not continue the current balance")
    elif statement.previous is not None:
        raise Conflict("preceding bank statement has not arrived")
    db.execute("INSERT INTO bank_statement VALUES(?,?,?,?,?,?,?,?,?)",
               (statement.number,statement.route,statement.currency,statement.period_start,statement.period_end,
                statement.previous,statement.opening,statement.closing,signature))
    for i,line in enumerate(statement.lines,1):
        if db.execute("SELECT 1 FROM bank_line WHERE route=? AND entry=?",(statement.route,line.entry)).fetchone():
            raise Conflict("bank entry has already been booked to this account")
        db.execute("INSERT INTO bank_line VALUES(?,?,?,?,?,?)",
                   (statement.route,line.entry,statement.number,i,line.kind,packed(line.document())))
    return result
