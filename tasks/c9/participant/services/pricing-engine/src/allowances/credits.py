"""Revoke a fraction of the allowance actually issued with the original purchase."""
from fractions import Fraction


def earned(pieces):
    return round(Fraction(sum(r["numerator"] for r in pieces), 10000))


def cumulative_credit(lot, units):
    face = lot["principal"]
    if not 0 <= units <= face:
        raise ValueError("returned units exceed the original purchase")
    if units==face:
        return lot["allowance"]
    if lot["credit_method"]=="proportional":
        return round(Fraction(lot["allowance"]*units, face))
    if lot["credit_method"]!="last-tranche-first":
        raise ValueError("invalid credit election in the original lot")
    # The surviving purchase remains at the *original* point on the turnover ladder.
    keep = face-units
    numerator = 0
    for row in lot["tranches"]:
        quantity = min(keep,row["end"]-row["start"])
        numerator += quantity*row["basis_points"]
        keep -= quantity
        if keep==0:
            break
    if keep:
        raise ValueError("the archived tranche file is incomplete")
    return lot["allowance"]-round(Fraction(numerator,10000))


def adjustment(lot, prior_units, prior_allowance, units):
    if cumulative_credit(lot,prior_units)!=prior_allowance:
        raise ValueError("earlier credit differs from the dated purchase receipt")
    returned = prior_units+units
    target = cumulative_credit(lot,returned)
    piece = target-prior_allowance
    if not 0<=piece<=lot["allowance"]-prior_allowance:
        raise ValueError("rebate credit is outside the remaining allowance")
    return {"returned":returned,"withdrawn":target,"credit":piece}
