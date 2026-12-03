"""Exchange and commission lines in the signed treasury circular."""
from dataclasses import asdict,dataclass
from hashlib import sha256
import json
import re


from .original_circular import text, integral, stamp, pack, Term


@dataclass(frozen=True)
class Circular:
    number: str
    issued_at: int
    effective: int
    revision: int
    terms: tuple

    @classmethod
    def read(cls,data):
        number = text(data["number"],"circular number")
        issued = stamp(data["issued_at"])
        effective = stamp(data["effective"])
        if effective<issued:
            raise ValueError("a circular must be issued by the beginning of its effective period")
        revision = integral(data["revision"],"revision",1,4096)
        items = data["terms"]
        if not isinstance(items,list) or not 1<=len(items)<=256:
            raise ValueError("one to 256 treasury lines required")
        terms = sorted((Term.from_request(row) for row in items),key=lambda t:(t.band,t.currency))
        if len({(t.band,t.currency) for t in terms})!=len(terms):
            raise ValueError("duplicate currency and band in circular")
        return cls(number,issued,effective,revision,tuple(terms))

    def document(self):
        return {**asdict(self),"terms":[asdict(t) for t in self.terms]}

    def checksum(self):
        return sha256(pack(self.document()).encode()).hexdigest()
