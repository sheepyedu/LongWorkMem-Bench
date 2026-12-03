from dataclasses import dataclass


@dataclass(frozen=True)
class Measures:
    principal: int = 0
    commission: int = 0
    count: int = 0

    def __post_init__(self):
        if any(type(v) is not int for v in (self.principal,self.commission,self.count)):
            raise ValueError("aggregate measures use integer accounting units")

    @property
    def proceeds(self):
        return self.principal-self.commission

    def __add__(self,other):
        if not isinstance(other,Measures):return NotImplemented
        return Measures(self.principal+other.principal,self.commission+other.commission,self.count+other.count)

    def __sub__(self,other):
        if not isinstance(other,Measures):return NotImplemented
        return Measures(self.principal-other.principal,self.commission-other.commission,self.count-other.count)

    def as_dict(self):
        return {"gross":self.principal,"fees":self.commission,"net":self.proceeds,"count":self.count}

    @classmethod
    def read(cls,row):
        return cls(row["gross"],row["fees"],row["movements"])


def accumulated(rows):
    total=Measures()
    for row in rows:
        total+=row
        yield total


def compose(entries,groups):
    """Aggregate only the explicitly requested groups and preserve input order."""
    result={group:Measures() for group in groups}
    for group,entry in entries:
        if group in result:result[group]+=entry
    return [(group,result[group]) for group in groups]
