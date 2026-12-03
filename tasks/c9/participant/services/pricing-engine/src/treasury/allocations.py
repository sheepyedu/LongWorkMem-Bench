"""Allocate one signed posting among explicit beneficiaries without losing a minor unit."""
from dataclasses import dataclass
from math import lcm
from .rational import Ratio


from .share_class import Beneficiary, split


def residual_voucher(principal,charges,quantum=100):
    if quantum<=0:raise ValueError("invalid output quantum")
    billed=Ratio(principal,quantum).round()
    components={}
    for name,amount in charges:
        if name in components:raise ValueError("charge component repeated")
        components[name]=Ratio(amount,quantum).round()
    return billed,components,billed-sum(components.values())


def partial_reversal(postings, reversed_before, requested):
    """Reverse cumulative shares under original weights; final reversal clears all residuals."""
    if not postings or any(type(v) is not int or v<0 for v in postings.values()):
        raise ValueError("positive original distribution required")
    total=sum(postings.values())
    if not 0<=reversed_before<=total or not 0<=requested<=total-reversed_before:
        raise ValueError("reversal exceeds unreversed original")
    if not total:return {account:0 for account in postings}
    weights=[Beneficiary(account,qty,idx) for idx,(account,qty) in enumerate(sorted(postings.items()))]
    # Allocate removed units monotonically. Using rounded independent partial credits can
    # revoke a unit from a beneficiary when its quotient crosses another's remainder.
    def cumulative(quantity):
        if quantity==total:return dict(postings)
        if quantity==0:return {b.account:0 for b in weights}
        # Each beneficiary's j-th unit is due at j / weight. Select the first
        # quantity due units, breaking ties by the stable beneficiary order.
        scale=lcm(*(b.shares for b in weights if b.shares))
        left,right=1,scale
        while left<right:
            middle=(left+right)//2
            if sum(middle*b.shares//scale for b in weights)>=quantity:
                right=middle
            else:
                left=middle+1
        result={b.account:(left-1)*b.shares//scale for b in weights}
        remainder=quantity-sum(result.values())
        for b in weights:
            if not remainder:break
            if left*b.shares//scale>result[b.account]:
                result[b.account]+=1
                remainder-=1
        return result
    old=cumulative(reversed_before);new=cumulative(reversed_before+requested)
    return {account:old[account]-new[account] for account in old}
