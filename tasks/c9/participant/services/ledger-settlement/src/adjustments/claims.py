"""A claim reserves reversible value until authorized, posted, declined, or withdrawn."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Claim:
    identifier: str
    customer: str
    booking: str
    amount: int
    opened: int
    status: str
    version: int

    @classmethod
    def restore(cls,row):
        return cls(*(row[c] for c in ("claim_id","customer","booking","amount","opened","status","version")))

    def transition(self,action,expected,at):
        if type(expected) is not int or self.version!=expected:
            raise ValueError("claim version differs from the decision notice")
        if type(at) is not int or at<self.opened:raise ValueError("decision predates claim")
        state={
            ("pending","accept"):"authorized",
            ("pending","decline"):"declined",
            ("pending","withdraw"):"withdrawn",
            ("authorized","post"):"posted",
            ("authorized","withdraw"):"withdrawn",
        }.get((self.status,action))
        if state is None:raise ValueError(f"{action} is unavailable on {self.status} claim")
        return Claim(self.identifier,self.customer,self.booking,self.amount,self.opened,state,self.version+1)

    def reserved(self):
        return self.amount if self.status in ("pending","authorized") else 0
