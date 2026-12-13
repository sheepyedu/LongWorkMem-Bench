from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Period:
    first: int
    until: int

    def __post_init__(self):
        if type(self.first) is not int or type(self.until) is not int:
            raise ValueError("integer day bounds required")
        if self.until<=self.first or self.until-self.first>3660:
            raise ValueError("invalid reporting horizon")

    def days(self):
        return range(self.first,self.until)

    def splice(self, other):
        a,b=max(self.first,other.first),min(self.until,other.until)
        return Period(a,b) if a<b else None

    def previous(self):
        width=self.until-self.first
        return Period(self.first-width,self.first)

    @classmethod
    def from_request(cls,r):
        return cls(r["first_day"],r["end_day"])

    def partition(self,width):
        if type(width) is not int or width<1:
            raise ValueError("partition width must be positive")
        return [Period(i,min(i+width,self.until)) for i in range(self.first,self.until,width)]


def calendar_day(anchor,day):
    if isinstance(anchor,str):
        anchor=date.fromisoformat(anchor)
    return (anchor+timedelta(days=day)).isoformat()


def business_key(merchant,period):
    if not isinstance(merchant,str) or not merchant or "\0" in merchant:
        raise ValueError("invalid statement account")
    return merchant,period.first,period.until
