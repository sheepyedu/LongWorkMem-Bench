"""Terms attached to a merchant pool. Every amendment starts on a commercial day."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json

from platform_runtime.httpd import Conflict
from attribution.scope import name


from .reserve_terms import integer, encode, digest, Policy


def register(store, request):
    terms = Policy.read(request)
    body = asdict(terms)
    seal = digest(body)
    predecessor = request.get("predecessor")
    if predecessor is not None:
        predecessor = name(predecessor)
    with store.write() as db:
        row = db.execute(
            "SELECT seal,predecessor FROM remittance_policy WHERE account=? AND mandate=?",
            (terms.account, terms.mandate)
        ).fetchone()
        if row:
            if (seal, predecessor) != tuple(row):
                raise Conflict("published reserve covenant is immutable")
        else:
            last = db.execute(
                "SELECT effective_day,seal FROM remittance_policy WHERE account=? ORDER BY effective_day DESC LIMIT 1",
                (terms.account,)
            ).fetchone()
            if last and (terms.effective_day <= last[0] or predecessor != last[1]):
                raise Conflict("new covenant must continue the latest signed edition")
            if last is None and predecessor is not None:
                raise Conflict("unknown predecessor for original reserve covenant")
            db.execute("INSERT INTO remittance_policy VALUES(?,?,?,?,?,?)",
                       (terms.account, terms.mandate, terms.effective_day, seal, predecessor, encode(body)))
    return {"mandate": terms.mandate, "seal": seal, "effective_day": terms.effective_day}


class Schedule:
    def __init__(self, db, account, until):
        self.editions = []
        for row in db.execute(
            "SELECT body,seal FROM remittance_policy WHERE account=? AND effective_day<? ORDER BY effective_day",
            (account, until)
        ):
            body = json.loads(row["body"])
            if digest(body) != row["seal"]:
                raise ValueError("recorded reserve covenant digest differs")
            self.editions.append(Policy.read(body))

    def on(self, day):
        return next((rule for rule in reversed(self.editions) if rule.effective_day <= day), None)
