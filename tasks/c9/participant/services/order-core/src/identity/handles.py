"""Stable merchant handles with distinct subject, registration and migration identifiers."""
from dataclasses import dataclass
from hashlib import sha256
import struct


def normalized(value):
    if not isinstance(value,str) or not value or value.strip()!=value or len(value.encode())>160:
        raise ValueError("noncanonical commercial handle")
    if any(ord(ch)<32 for ch in value):raise ValueError("unsupported commercial handle")
    return value


def handle(namespace,*fields):
    h=sha256()
    for field in [namespace,*fields]:
        data=normalized(field).encode()
        h.update(struct.pack(">I",len(data)))
        h.update(data)
    return h.hexdigest()[:32]


@dataclass(frozen=True)
class Subject:
    owner: str
    market: str
    sales_key: str

    @classmethod
    def read(cls,r):
        return cls(normalized(r["owner"]),normalized(r["market"]),normalized(r["sales_key"]))

    def original(self):
        return handle("crm/original",self.owner,self.market,self.sales_key)

    def edition(self,epoch,round_id):
        if type(epoch) is not int or epoch<0:raise ValueError("invalid registration instant")
        return handle("crm/registered",self.original(),str(epoch),normalized(round_id))
