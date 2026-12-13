from dataclasses import dataclass
from closebook.boundaries import Period
import json


def name(value):
    if not isinstance(value,str) or not value.strip() or len(value)>180:
        raise ValueError("nonempty account or statement identifier required")
    return value


@dataclass(frozen=True)
class Scope:
    account: str
    period: Period
    markets: tuple

    @classmethod
    def parse(cls, request):
        markets = request.get("markets",[])
        if not isinstance(markets,list) or len(markets)>64:
            raise ValueError("invalid market selection")
        values = tuple(sorted(name(v) for v in markets))
        if len(set(values)) != len(values):
            raise ValueError("market selection contains repeated entries")
        return cls(name(request["account"]),Period.from_request(request),values)

    def identity(self):
        return json.dumps([self.account,self.period.first,self.period.until,self.markets],
                          separators=(",",":"),ensure_ascii=False)

    def postings(self, db):
        # Only accepted publications belong to the reporting replica. The owner's
        # accounting sequence can contain holes and is independent of a commercial day.
        params = [self.account,self.period.first*86400,self.period.until*86400]
        query = """SELECT i.entry FROM handled h JOIN inbox i ON i.position=h.position
                   WHERE json_extract(i.entry,'$.cohort')=?
                     AND json_extract(i.entry,'$.effective_at')>=?
                     AND json_extract(i.entry,'$.effective_at')<?"""
        if self.markets:
            query += " AND json_extract(i.entry,'$.region') IN ("+",".join("?" for _ in self.markets)+")"
            params.extend(self.markets)
        for row in db.execute(query+" ORDER BY h.position",params):
            yield json.loads(row["entry"])
