"""Terms offered by the forward dealing desk, before a merchant nominates bookings."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json

from publication.terms import integral, stamp, text


from .signed_offer import packed, seal, Offer


@dataclass(frozen=True)
class Nomination:
    ticket: str
    offer_seal: str
    booking: str
    sequence: int
    committed_at: int
    units: int

    @classmethod
    def read(cls, data):
        return cls(
            text(data["ticket"], "ticket"), text(data["offer_seal"], "sealed offer"),
            text(data["booking"], "booking"), integral(data["sequence"], "sequence", 1, 2**63-1),
            stamp(data["committed_at"]), integral(data["units"], "partial face", 1, 10**12)
        )
