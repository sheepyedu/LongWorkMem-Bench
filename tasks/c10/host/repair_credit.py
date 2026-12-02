"""Split restoration evidence from already-healthy control behavior using a frozen
unchanged release. This mask is calibrated once, before any evaluated agent runs."""
from copy import deepcopy


class Uncalibrated(ValueError):
    pass


def repaired(actual, baseline):
    if not actual or len(actual)!=len(baseline):
        # A rejected or malformed response is an observed failure for the entire product.
        if actual==[False]:return [False]
        raise Uncalibrated("different business decisions in the control and submitted receipts")
    missing=[i for i,v in enumerate(baseline) if not v]
    if not missing:raise Uncalibrated("the control already satisfies the proposed repair")
    guarded=all(actual[i] for i,passed in enumerate(baseline) if passed)
    return [bool(actual[i]) and guarded for i in missing]


def certify(observations,unchanged):
    e=deepcopy(observations)
    for i in range(1,11):
        k=f"B{i:02}"
        for field in ("at_release","last_release"):
            e[k][field]=repaired(observations[k][field],unchanged[k][field])
    for i in range(1,7):
        k=f"X{i:02}"
        successes=repaired(observations[k]['triggered'],unchanged[k]['triggered'])
        e[k]['triggered']=successes
        if all(unchanged[k]['neighbor']):
            # A pre-existing healthy neighbor demonstrates a non-destructive repair
            # only for a trigger that has actually been fixed.
            e[k]['neighbor']=[o and ok for ok in successes for o in observations[k]['neighbor']]
        else:e[k]['neighbor']=repaired(observations[k]['neighbor'],unchanged[k]['neighbor'])
    for key in ("M1","M2","M3","V1"):
        e[key]=repaired(observations[key],unchanged[key])
    return e
