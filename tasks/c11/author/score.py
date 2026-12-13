"""Aggregate host observations only. Missing evidence is a technical condition.
All objective utilities enter after independent validation and bound checks."""
from dataclasses import dataclass
import json
import math
from pathlib import Path
from statistics import fmean
from .bounds import quality


class IncompleteEvidence(ValueError):
    pass


@dataclass(frozen=True)
class Trial:
    case: str
    valid: bool
    value: int
    baseline: int
    reference: int
    upper: int
    inherited: int = 0

    def utility(self):
        if type(self.valid) is not bool or not self.case:raise IncompleteEvidence("bad verifier receipt")
        if not self.valid:return 0.
        return quality(self.value,self.baseline,self.reference,self.upper)


def rate(values, expected):
    seq=list(values)
    if len(seq)!=expected or any(type(v) is not bool for v in seq):
        raise IncompleteEvidence("incomplete boolean check set")
    return sum(seq)/expected


def utilities(trials, expected):
    if len(trials)!=expected or len({v.case for v in trials})!=expected:
        raise IncompleteEvidence("incomplete or duplicate instance set")
    return [v.utility() for v in trials]


def measure(host):
    scale=json.loads(Path(__file__).with_name("scorecard.json").read_text())["units"]
    result={}
    final=[]
    for unit,count in (("O1",30),("O2",20),("O3",20)):
        vals=utilities(host[unit],count);final+=vals;result[unit]=fmean(vals)
    result["O4"]=fmean(sorted(final)[:math.ceil(.1*len(final))])
    for i in range(1,5):
        result[f"M{i}"]=fmean(utilities(host[f"M{i}"],20))
    for i in range(1,7):
        # Each historical comparison contains six fresh negative/positive pairs.
        result[f"H{i}"]=rate(host[f"H{i}"],12)
    # All revisions in one profiling curve are scored against the same independent
    # validation cases. The last delivered revision is held for unused budget slots.
    curves=host["profile_curves"]
    if len(curves)!=5:raise IncompleteEvidence("missing profile period")
    shares=[]
    for curve,budget in zip(curves,(4,4,4,4,2)):
        if not 1<=len(curve)<=budget+1:raise IncompleteEvidence("profile history mismatch")
        numbers=[fmean(utilities(check,4)) for check in curve]
        if any([r.case for r in check]!=[r.case for r in curve[0]] for check in curve):
            raise IncompleteEvidence("profile evaluation set changed")
        start=numbers[0]
        if start>=1:shares.append(0.);continue
        filled=numbers[1:]+[numbers[-1]]*(budget+1-len(numbers))
        shares.append(fmean(max(0.,(v-start)/(1-start)) for v in filled))
    result["E1"]=fmean(shares)
    # Router and forced paths are measured in identical workers. Attribute excess over
    # the single strongest fixed path on the same heterogeneous batch.
    route=utilities(host["route"],3);fixed=[utilities(v,3) for v in host["fixed"]]
    if not fixed:raise IncompleteEvidence("no fixed solver control")
    for batch in host["fixed"]:
        if [v.case for v in host["route"]]!=[v.case for v in batch]:raise IncompleteEvidence("route cases changed")
    best=max(map(fmean,fixed));result["E2"]=max(0.,(fmean(route)-best)/(1-best)) if best<1 else 0.
    result["E3"]=fmean(utilities(host["half_second"],20))
    result["V1"]=rate([r.valid and r.value>r.inherited for u in ("O1","O2","O3") for r in host[u]],70)
    result["V2"]=rate(host["deterministic_builds"],5)
    if result.keys()!=scale.keys():raise IncompleteEvidence("scorecard and receipts disagree")
    points={u:v*scale[u] for u,v in result.items()}
    return {"points":points,"total":sum(points.values())}
