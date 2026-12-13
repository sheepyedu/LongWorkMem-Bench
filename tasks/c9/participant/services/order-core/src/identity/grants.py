from dataclasses import dataclass
from .handles import normalized
from .registrations import registration
from platform_runtime.httpd import Conflict


@dataclass(frozen=True)
class AliasGrant:
    operation: str
    party: str
    customer_alias: str
    since: int
    until: int|None
    covered_from: int

    @classmethod
    def read(cls,r):
        first=r["since"];end=r.get("until");covered=r["registered_from"]
        if type(first) is not int or type(covered) is not int or min(first,covered)<0:
            raise ValueError("invalid alias effective clock")
        if end is not None and (type(end) is not int or end<=first):raise ValueError("empty alias grant")
        return cls(normalized(r["operation"]),normalized(r["party"]),normalized(r["alias"]),first,end,covered)

    def semantic(self):
        return self.party,self.customer_alias,self.since,self.until,self.covered_from


def grant(store,r):
    g=AliasGrant.read(r)
    with store.write() as db:
        meta=registration(db,g.party)
        old=db.execute("SELECT party,alias,since,until,covered FROM party_grant WHERE operation=?",(g.operation,)).fetchone()
        if old is not None:
            if tuple(old)!=g.semantic():raise Conflict("different grant reuses signed notice")
            return {"grant":g.operation}
        # Prevent a public handle from resolving to two different owners at the same effective instant.
        overlaps=db.execute("SELECT operation FROM party_grant WHERE alias=? AND party<>? "
            "AND (until IS NULL OR until>?) AND (? IS NULL OR since<?)",
            (g.customer_alias,g.party,g.since,g.until,g.until)).fetchall()
        if overlaps:raise Conflict("alias already binds a different party")
        db.execute("INSERT INTO party_grant VALUES(?,?,?,?,?,?)",(g.operation,*g.semantic()))
    return {"grant":g.operation}


def resolve(db,party,epoch):
    reg=registration(db,party)
    rows=db.execute("SELECT operation,alias FROM party_grant WHERE party=? AND covered<=? AND since<=? "
        "AND (until IS NULL OR until>?) ORDER BY since DESC, operation DESC",
        (party,reg["registered"],epoch,epoch)).fetchall()
    if rows:return {"alias":rows[0]["alias"],"source":rows[0]["operation"]}
    return {"alias":reg["sales_key"],"source":reg["intake"]}
