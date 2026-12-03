"""A signed posting vector can be composed, inverted, or certified without changing units."""
from collections import defaultdict
from dataclasses import dataclass
from .accounts import resolve
from .currencies import REGISTER


@dataclass(frozen=True)
class Leg:
    account: str
    amount: int

    def __post_init__(self):
        resolve(self.account)
        if type(self.amount) is not int or not -(2**63)<=self.amount<2**63:
            raise ValueError("invalid journal leg")


class Vector:
    def __init__(self,currency,items):
        if currency not in REGISTER:raise ValueError("unregistered denomination")
        self.currency=currency
        amounts=defaultdict(int)
        for leg in items:amounts[resolve(leg.account).role]+=leg.amount
        self.legs=tuple(Leg(a,amounts[a]) for a in sorted(amounts))
        if sum(l.amount for l in self.legs)!=0:raise ValueError("unbalanced movement vector")

    @classmethod
    def clearing(cls,currency,principal,commission,withheld=0):
        if any(type(v) is not int for v in (principal,commission,withheld)):raise ValueError("invalid integer amounts")
        if min(principal,commission,withheld)<0 or principal<commission+withheld:
            raise ValueError("deductions exceed principal")
        items=[Leg("clearing",principal),Leg("merchant",-(principal-commission-withheld)),Leg("commission",-commission)]
        if withheld:items.append(Leg("withheld",-withheld))
        return cls(currency,items)

    def reverse(self):
        return Vector(self.currency,[Leg(l.account,-l.amount) for l in self.legs])

    def merge(self,other):
        if self.currency!=other.currency:raise ValueError("currency conversion must precede aggregation")
        return Vector(self.currency,self.legs+other.legs)

    def rendered(self):
        den=REGISTER[self.currency]
        return [{"account":resolve(l.account).number,"signed_atoms":l.amount,"display":den.print(l.amount)}
                for l in self.legs]
