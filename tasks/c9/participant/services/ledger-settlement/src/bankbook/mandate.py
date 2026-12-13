"""Immutable remittance instructions selected by the cash-file date."""
from dataclasses import dataclass
import json

from correspondence.advice import digest, integer, label, packed
from platform_runtime.httpd import Conflict
from .calendar import BusinessCalendar, day


@dataclass(frozen=True)
class Mandate:
    owner: str
    market: str
    currency: str
    route: str
    starts: str
    authority: str
    lag: int
    convention: str
    calendar: BusinessCalendar

    @classmethod
    def read(cls, record):
        owner = label(record["owner"], "merchant")
        market = label(record["market"], "market")
        route = label(record["route"], "clearing account")
        currency = label(record["currency"], "cash unit")
        if len(currency) != 3 or not currency.isascii() or not currency.isalpha() or not currency.isupper():
            raise ValueError("invalid cash unit")
        starts = day(record["starts"]).isoformat()
        authority = label(record["authority"], "signatory reference")
        lag = integer(record["lag"], "settlement lag", 0, 366)
        convention = record["convention"]
        if convention not in ("following", "preceding", "modified-following"):
            raise ValueError("unknown clearing convention")
        calendar = BusinessCalendar.from_record(record["calendar"])
        return cls(owner,market,currency,route,starts,authority,lag,convention,calendar)

    def document(self):
        return {
            "owner": self.owner, "market": self.market, "currency": self.currency,
            "route": self.route, "starts": self.starts, "authority": self.authority,
            "lag": self.lag, "convention": self.convention, "calendar": self.calendar.document(),
        }

    def due(self, cutoff):
        return self.calendar.settlement(day(cutoff), self.lag, self.convention).isoformat()


def install(store, request):
    mandate = Mandate.read(request)
    body = packed(mandate.document())
    proof = digest(mandate.document())
    with store.write() as db:
        known = db.execute("SELECT body FROM bank_mandate WHERE authority=?", (mandate.authority,)).fetchone()
        if known is not None:
            if known["body"] != body:
                raise Conflict("an executed authority already identifies other bank terms")
        else:
            occupied = db.execute("SELECT authority FROM bank_mandate WHERE owner=? AND market=? AND starts=?",
                                  (mandate.owner,mandate.market,mandate.starts)).fetchone()
            if occupied is not None:
                raise Conflict("another signed authority begins on this date")
            db.execute("INSERT INTO bank_mandate VALUES(?,?,?,?,?,?)",
                       (mandate.authority,mandate.owner,mandate.market,mandate.starts,proof,body))
    return {"authority":mandate.authority, "digest":proof}


def resolve(db, owner, market, cutoff):
    row = db.execute("SELECT body FROM bank_mandate WHERE owner=? AND market IN (?, '*') AND starts<=? "
                     "ORDER BY CASE WHEN market=? THEN 0 ELSE 1 END, starts DESC LIMIT 1",
                     (owner,market,cutoff,market)).fetchone()
    if row is None:
        raise Conflict(f"no executed cash authority for {owner} in {market} on {cutoff}")
    return Mandate.read(json.loads(row["body"]))
