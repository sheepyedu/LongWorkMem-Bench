from dataclasses import dataclass


@dataclass(frozen=True)
class Beneficiary:
    account: str
    shares: int
    rank: int

    def __post_init__(self):
        if not self.account or type(self.shares) is not int or self.shares<0:raise ValueError("invalid allocation")


def split(amount, items):
    if type(amount) is not int:raise ValueError("settlement units must be integral")
    if len({b.account for b in items})!=len(items):
        raise ValueError("duplicate beneficiary account")
    total=sum(b.shares for b in items)
    if not total:raise ValueError("no beneficiary has shares")
    divided={};remainders=[]
    for b in items:
        value,left=divmod(abs(amount)*b.shares,total)
        divided[b.account]=value
        if left:remainders.append((-left,b.rank,b.account))
    extras=abs(amount)-sum(divided.values())
    for _,_,account in sorted(remainders)[:extras]:divided[account]+=1
    sign=-1 if amount<0 else 1
    return {b.account:sign*divided[b.account] for b in items}
