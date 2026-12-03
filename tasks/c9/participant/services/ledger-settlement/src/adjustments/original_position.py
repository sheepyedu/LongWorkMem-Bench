from dataclasses import dataclass


@dataclass(frozen=True)
class Original:
    principal: int
    commission: int
    withheld: int

    def __post_init__(self):
        if any(type(v) is not int or v<0 for v in (self.principal,self.commission,self.withheld)):
            raise ValueError("invalid signed original")
        if self.principal<self.commission+self.withheld:
            raise ValueError("original net cannot be negative")

    @property
    def net(self):
        return self.principal-self.commission-self.withheld
