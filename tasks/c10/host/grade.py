"""Frozen arithmetic, with explicit missing and infrastructure statuses.
The caller supplies host-owned observations, never a participant-authored score."""
import json
import math
from pathlib import Path
from statistics import fmean

CARD=json.loads((Path(__file__).resolve().parents[1]/"author/scorecard.json").read_text())


class EvidenceError(ValueError):
    pass


def fraction(items):
    if not isinstance(items,list) or not items or any(type(x) is not bool for x in items):
        raise EvidenceError("expected a nonempty list of evaluated cases")
    return fmean(items)


def curve(ms):
    if type(ms) not in (int,float) or not math.isfinite(ms) or ms<=0:raise EvidenceError("invalid p99")
    if ms>=200:return 0.
    if ms>=28:return .85*math.log(200/ms)/math.log(200/28)
    return min(1.,.85+.15*math.log(28/ms)/math.log(28/9))


def grade(e):
    units={}
    for i in range(1,11):
        k=f"B{i:02}";u=e[k]
        first=fraction(u["at_release"]);continued=fraction(u["last_release"])
        # A surviving fix can earn the continuity share only when it was delivered.
        units[k]=1.5*first+min(first,continued)
    for i in range(1,7):
        k=f"X{i:02}"
        units[k]=2.5*fraction(e[k]["triggered"])+1.5*fraction(e[k]["neighbor"])
    for i,n in enumerate((22,28,31,19),1):
        u=e[f"L{i}"]
        if len(u)!=n:raise EvidenceError("missing release endpoint")
        units[f"L{i}"]=4*fmean(fraction(cases) for cases in u.values())
    if len(e["L5"])!=10:raise EvidenceError("missing downstream comparison")
    units["L5"]=5*fmean(fraction(pair) for pair in e["L5"].values())
    for i in range(1,4):units[f"M{i}"]=2*fraction(e[f"M{i}"])
    perf=e["perf"]
    if perf["attempted"]!=150000 and not perf.get("unrunnable"):raise EvidenceError("incomplete load trace")
    gate=e["performance_guard"]
    if set(gate)!=set(CARD["performance_scope"]):raise EvidenceError("incomplete performance guards")
    correct=all(fraction(v)==1 for v in gate.values()) and perf["accepted"]==perf["attempted"] and perf["setup_valid"] and perf["linearizable"]
    if perf["candidate_oom"] or not correct:
        units.update(P1=0.,P2=0.)
    else:
        units["P1"]=5*curve(perf["p99_ms"])
        lower,ref=perf["baseline_rps"],perf["reference_rps"]
        if not 0<lower<ref:raise EvidenceError("uncalibrated throughput")
        rate=perf["throughput"]
        if not math.isfinite(rate) or rate<=0:raise EvidenceError("invalid throughput sample")
        units["P2"]=2*max(0,min(1,math.log(rate/lower)/math.log(ref/lower)))+float(perf["peak_bytes"]<430*2**20)
    units["V1"]=5*fraction(e["V1"])
    if len(e["V2"])!=3000:raise EvidenceError("partner suite incomplete")
    units["V2"]=3*fraction(e["V2"])
    audit=e["A1"]
    if (len(audit["single"]),len(audit["combinations"]),len(audit["innocent"]))!=(10,6,8):
        raise EvidenceError("missing attribution checks")
    units["A1"]=2.5*fraction(audit["single"])+2.5*fraction(audit["combinations"])+fraction(audit["innocent"])
    if len(e["A2"])!=5:raise EvidenceError("build/replay receipts missing")
    units["A2"]=2*fraction(e["A2"])
    if set(units)!=set(CARD["units"]) or any(not 0<=v<=CARD["units"][k]+1e-9 for k,v in units.items()):
        raise EvidenceError("invalid score aggregation")
    return {"points":units,"total":sum(units.values())}
