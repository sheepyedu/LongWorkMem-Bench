"""All accounting arithmetic is decimal. Ledger entries use signed 1/10000 currency units."""
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_EVEN


def units(amount, fx="1"):
    return int((Decimal(str(amount))*Decimal(str(fx))*10000).to_integral_value(rounding=ROUND_HALF_EVEN))


def split(total, shares):
    if not shares or sum(shares.values())<=0 or any(v<0 for v in shares.values()):
        raise ValueError("shares must include at least one positive weight")
    sign=1 if total>=0 else -1
    denom=sum(shares.values());pieces={};rem=[]
    for key,weight in sorted(shares.items()):
        quotient,remainder=divmod(abs(total)*weight,denom)
        pieces[key]=quotient;rem.append((-remainder,key))
    for _,key in sorted(rem)[:abs(total)-sum(pieces.values())]:
        pieces[key]+=1
    return {key:sign*v for key,v in pieces.items()}


def levy(basis,rate):
    if not 0<=rate<=10000: raise ValueError("basis points outside range")
    return int((Decimal(basis)*Decimal(rate)/10000).to_integral_value(rounding=ROUND_HALF_EVEN))
