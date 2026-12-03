from dataclasses import dataclass
from hashlib import sha256
import json


def text(value,field):
    if not isinstance(value,str) or not value or len(value)>256 or any(ord(c)<32 for c in value):
        raise ValueError("invalid "+field)
    return value


def ordinal(value,field):
    if type(value) is not int or not 0<=value<=2**63-1:
        raise ValueError("invalid nonnegative "+field)
    return value


def signature(value):
    raw=json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    return sha256(raw.encode()).hexdigest()


@dataclass(frozen=True)
class File:
    merchant: str
    booking: str

    @classmethod
    def read(cls,row):
        return cls(text(row["merchant"],"merchant"),text(row["booking"],"booking reference"))


@dataclass(frozen=True)
class Boundary:
    receipt: int
    committed_through: int | None
    received_through: int | None

    @classmethod
    def read(cls,db,request):
        last=db.execute("SELECT coalesce(max(rowid),0) FROM intake").fetchone()[0]
        stop=ordinal(request.get("through_receipt",last),"receipt cutoff")
        if stop>last:raise ValueError("case register cutoff has not been issued")
        effective=request.get("committed_through")
        received=request.get("received_through")
        if effective is not None:ordinal(effective,"commitment cutoff")
        if received is not None:ordinal(received,"receipt time")
        return cls(stop,effective,received)

    def admits(self,commitment,arrival):
        return ((self.committed_through is None or commitment<=self.committed_through)
                and (self.received_through is None or arrival<=self.received_through))

    def export(self):
        return {"through_receipt":self.receipt,"committed_through":self.committed_through,
                "received_through":self.received_through}
