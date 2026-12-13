"""The inbound copy of a counterparty closing statement, expressed in cash minor units."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json


from .representation import integer, label, packed, digest


@dataclass(frozen=True)
class Advice:
    receipt_key: str
    customer: str
    origin: str
    format: str
    sequence: int
    principal: int
    commission: int
    proceeds: int

    @classmethod
    def read(cls, data):
        if not isinstance(data, dict):
            raise ValueError("statement item must be an object")
        strings = {name: label(data[name], name) for name in ("receipt_key", "customer", "origin", "format")}
        seq = integer(data["sequence"], "sequence", 1, 2**63-1)
        money = {name: integer(data[name], name, -(10**14), 10**14)
                 for name in ("principal", "commission", "proceeds")}
        # An unbalanced external record is admissible evidence for an exception.
        return cls(**strings, sequence=seq, **money)

    def as_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Envelope:
    document: str
    first: int
    last: int
    pages: int

    @classmethod
    def read(cls, data):
        identifier = label(data["document"], "statement number")
        first = integer(data["first_position"], "first position", 1, 2**63-1)
        last = integer(data["last_position"], "last position", first, min(first+10000, 2**63-1))
        pages = integer(data["pages"], "page count", 1, 128)
        return cls(identifier, first, last, pages)
