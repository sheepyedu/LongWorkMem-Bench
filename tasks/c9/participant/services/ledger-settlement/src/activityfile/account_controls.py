from dataclasses import dataclass
from .records import amount


@dataclass(frozen=True)
class Summary:
    opening: int
    closing: int
    debits: int | None
    credits: int | None
    control: int
    counts: dict

    @classmethod
    def decode(cls, parts):
        if len(parts)%4:
            raise ValueError("incomplete account status/amount/count/funds group")
        amounts={}
        counts={}
        for at in range(0,len(parts),4):
            code, raw, count, funds=parts[at:at+4]
            if code not in ("010","015","100","400") or code in amounts or funds not in ("","Z"):
                raise ValueError("unknown or repeated account status item")
            balance=code in ("010","015")
            if balance and count:
                raise ValueError("bank balance cannot declare a transaction count")
            amounts[code]=amount(raw,signed=balance)
            if count:
                counts[code]=amount(count)
        if not {"010","015"} <= amounts.keys():
            raise ValueError("missing opening or closing booked cash")
        return cls(amounts["010"],amounts["015"],amounts.get("400"),amounts.get("100"),sum(amounts.values()),counts)

    def verify(self, debits, credits, debit_count, credit_count):
        if self.opening + credits - debits != self.closing:
            raise ValueError("bank movement total differs from its closing balance")
        for optional,known in ((self.debits,debits),(self.credits,credits),
                               (self.counts.get("400"),debit_count),(self.counts.get("100"),credit_count)):
            if optional is not None and optional!=known:
                raise ValueError("daily transaction summary does not reconcile")
