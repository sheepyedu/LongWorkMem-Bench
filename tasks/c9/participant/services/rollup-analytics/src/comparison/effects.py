"""Separate a change in movement count from a change in average signed value per movement."""
from fractions import Fraction
from closebook.measures import Measures

from .calendar_mix import CATEGORIES, split, display


def compare(prior,current):
    prior=prior or Measures()
    current=current or Measures()
    delta=current-prior
    exact_principal=split(prior.count,prior.principal,current.count,current.principal)
    exact_fee=split(prior.count,prior.commission,current.count,current.commission)
    gross=display(exact_principal,delta.principal)
    fee=display(exact_fee,delta.commission)
    lines=[]
    for key in CATEGORIES:
        principal=exact_principal[key]
        commission=exact_fee[key]
        lines.append({"kind":key,"gross":gross[key],"fees":fee[key],"net":gross[key]-fee[key],
                      "exact_gross":[principal.numerator,principal.denominator],
                      "exact_fees":[commission.numerator,commission.denominator]})
    return {"before":prior.as_dict(),"after":current.as_dict(),"change":delta.as_dict(),"effects":lines}


def summarize(rows):
    result={key:{"gross":0,"fees":0,"net":0} for key in CATEGORIES}
    totals=Measures()
    for row in rows:
        movement=row["change"]
        totals+=Measures(movement["gross"],movement["fees"],movement["count"])
        for effect in row["effects"]:
            aggregate=result[effect["kind"]]
            for metric in aggregate:
                aggregate[metric]+=effect[metric]
    if any(sum(val[k] for val in result.values())!=totals.as_dict()[k] for k in ("gross","fees","net")):
        raise ArithmeticError("published market comparison differs from the control amount")
    return totals,result
