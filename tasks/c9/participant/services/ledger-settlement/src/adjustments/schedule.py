"""Cumulative entitlement release. Every final correction closes the original allocation."""
from dataclasses import dataclass
from fractions import Fraction


from .original_position import Original


@dataclass(frozen=True)
class Shares:
    principal: int
    commission: int
    withheld: int

    @property
    def recipient(self):
        return self.principal-self.commission-self.withheld

    def difference(self,previous):
        return Shares(self.principal-previous.principal,self.commission-previous.commission,
                      self.withheld-previous.withheld)

    def as_dict(self):
        return {"principal":self.principal,"commission":self.commission,"withheld":self.withheld,
                "recipient":self.recipient}


def cumulative(original, applied):
    if type(applied) is not int or not 0<=applied<=original.principal:
        raise ValueError("out-of-bounds correction")
    if applied==0:return Shares(0,0,0)
    # Accrue the aggregate deduction before allocating its constituent legs. This ensures
    # a nonnegative recipient delta even on a one-atom correction that crosses a tie.
    deductions=original.commission+original.withheld
    total=(applied*deductions)//original.principal
    commission=(total*original.commission)//deductions if deductions else 0
    return Shares(applied,commission,total-commission)


def installment(original,already,ask):
    if type(ask) is not int or ask<=0:raise ValueError("positive correction required")
    before=cumulative(original,already)
    after=cumulative(original,already+ask)
    return after.difference(before)
