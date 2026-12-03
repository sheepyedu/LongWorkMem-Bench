"""Exact treasury quantities. Normalize factors before multiplying monetary balances."""
from dataclasses import dataclass
from math import gcd


@dataclass(frozen=True)
class Ratio:
    numerator: int
    denominator: int

    def __post_init__(self):
        n,d=self.numerator,self.denominator
        if type(n) is not int or type(d) is not int or d==0:raise ValueError("invalid rational value")
        if d<0:n,d=-n,-d
        scale=gcd(n,d)
        object.__setattr__(self,"numerator",n//scale)
        object.__setattr__(self,"denominator",d//scale)

    @classmethod
    def decimal(cls,text):
        if not isinstance(text,str):raise ValueError("decimal must be text")
        sign=-1 if text.startswith("-") else 1
        digits=text[1:] if text.startswith(("-","+")) else text
        parts=digits.split(".")
        if len(parts)>2 or not all(part.isascii() and part.isdigit() for part in parts):
            raise ValueError("non-decimal currency ratio")
        if len(digits)>39:raise ValueError("currency ratio too precise")
        precision=len(parts[-1]) if len(parts)==2 else 0
        return cls(sign*int("".join(parts)),10**precision)

    def __mul__(self,other):
        if isinstance(other,int) and not isinstance(other,bool):other=Ratio(other,1)
        if not isinstance(other,Ratio):return NotImplemented
        # Cancel on both cross-products before constructing the result.
        a,b=self.numerator,self.denominator
        c,d=other.numerator,other.denominator
        scale1=gcd(a,d);scale2=gcd(c,b)
        return Ratio((a//scale1)*(c//scale2),(b//scale2)*(d//scale1))

    def inverse(self):
        if not self.numerator:raise ValueError("zero rate has no reciprocal")
        return Ratio(self.denominator,self.numerator)

    def round(self,mode="even"):
        n,d=self.numerator,self.denominator
        whole,rem=divmod(abs(n),d)
        if mode=="even":up=rem*2>d or rem*2==d and whole%2==1
        elif mode=="away":up=rem*2>=d
        elif mode=="floor":up=n<0 and rem>0
        elif mode=="ceiling":up=n>=0 and rem>0
        elif mode=="truncate":up=False
        else:raise ValueError("unknown monetary rounding mode")
        return (-1 if n<0 else 1)*(whole+int(up))


def quantum(amount, tick, mode="even"):
    if type(tick) is not int or tick<=0:raise ValueError("tick requires positive whole units")
    return (amount*Ratio(1,tick)).round(mode)*tick
