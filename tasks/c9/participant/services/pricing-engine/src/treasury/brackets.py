"""Volume-tier and graduated charging schedules used by negotiated agreements."""
from dataclasses import dataclass
from .rational import Ratio


@dataclass(frozen=True)
class Bracket:
    start: int
    basis_points: int
    flat: int = 0

    def __post_init__(self):
        for x in (self.start,self.basis_points,self.flat):
            if type(x) is not int or x<0:raise ValueError("invalid tariff tier")
        if self.basis_points>10000:raise ValueError("percentage exceeds principal")


class Schedule:
    def __init__(self,brackets,minimum=0,maximum=None):
        self.brackets=tuple(sorted(brackets,key=lambda x:x.start))
        if not self.brackets or self.brackets[0].start!=0:raise ValueError("initial tier must start at zero")
        if len({b.start for b in self.brackets})!=len(self.brackets):raise ValueError("ambiguous tier threshold")
        if type(minimum) is not int or minimum<0:raise ValueError("fee floor requires a nonnegative quantum")
        if maximum is not None and (type(maximum) is not int or maximum<minimum):raise ValueError("fee cap below floor")
        self.minimum,self.maximum=minimum,maximum

    def eligible(self,volume):
        if type(volume) is not int or volume<0:raise ValueError("negative certified volume")
        return next(b for b in reversed(self.brackets) if b.start<=volume)

    def cap(self,fee):
        value=max(self.minimum,fee)
        return value if self.maximum is None else min(value,self.maximum)

    def volume_charge(self,principal,certified_volume):
        if type(principal) is not int or principal<0:raise ValueError("invalid charge base")
        b=self.eligible(certified_volume)
        fee=Ratio(principal*b.basis_points,10000).round()+b.flat
        return {"fee":self.cap(fee),"tier":b.start,"basis_points":b.basis_points,"flat":b.flat}

    def graduated_charge(self,start,increment):
        if min(start,increment)<0:raise ValueError("negative monthly volume")
        end=start+increment
        accrued=0;fixed=0;explanation=[]
        for i,b in enumerate(self.brackets):
            stop=self.brackets[i+1].start if i+1<len(self.brackets) else end
            width=max(0,min(end,stop)-max(start,b.start))
            if width==0:continue
            accrued+=width*b.basis_points
            fixed+=b.flat
            explanation.append({"threshold":b.start,"units":width,"basis_points":b.basis_points,"flat":b.flat})
        charge=Ratio(accrued,10000).round()+fixed
        return {"fee":self.cap(charge),"pieces":explanation}
