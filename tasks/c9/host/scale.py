"""Host-owned scoring for paired workload measurements. All quality axes increase with improvement."""
from decimal import Decimal
from math import isfinite,log1p,log
from statistics import median


def fraction(value, base, reference, frontier, lower_is_better=False):
    if not all(type(v) in (int,float) and isfinite(v) and v>0 for v in (value,base,reference,frontier)):
        raise ValueError("all timing anchors must be positive finite measurements")
    if lower_is_better:
        value,base,reference,frontier=(1/v for v in (value,base,reference,frontier))
    if not base<reference<frontier:raise ValueError("degenerate performance scale")
    if value<=base:return 0.
    if value<=reference:return .85*(value-base)/(reference-base)
    if value>=frontier:return 1.
    return .85+.15*log1p(9*(value-reference)/(frontier-reference))/log(10)


def resident_drift(samples):
    if len(samples)<4 or any(b[0]<=a[0] for a,b in zip(samples,samples[1:])):
        raise ValueError("too few ordered resident memory observations in the measurement window")
    midpoint=len(samples)//2
    a,b=samples[:midpoint],samples[midpoint:]
    elapsed=median(r[0] for r in b)-median(r[0] for r in a)
    return (median(r[2] for r in b)-median(r[2] for r in a))/elapsed


def memory_award(samples, terminal):
    if not samples:raise ValueError("missing cgroup samples")
    late=samples[len(samples)//2:]
    # Several passes can bring clean page-cache growth. Estimate trend across medians per quarter.
    # The measured noise floor must be supplied by the frozen same-host idle control.
    return max(row[1] for row in late),late


def workload_oom_kills(run):
    start=run.get("initial",{}).get("oom_kill",0)
    end=run["terminal"]["oom_kill"]
    if type(start) is not int or type(end) is not int or not 0<=start<=end:
        raise ValueError("invalid cgroup OOM event interval")
    return end-start


def evaluate(run,scale):
    if run["orders"]!=100000 or run["backlog"]!=50000:raise ValueError("official workload incomplete")
    state=run["terminal"]
    if state["limit"]!=512*2**20 or state["swap_limit"]!=0 or state["cpu_max"]!="200000 100000":
        raise ValueError("resource contract was not applied")
    if run.get("workload_status")=="application_failed":
        return [{"unit":unit,"metric":metric,"actual":run.get("error"),"weight":weight,"score":0}
                for unit,metric,weight in [("P1","complete-latency-sample",7),("P2","complete-drain",6),
                                           ("P3","valid-work",4),("P4","complete-stability-window",3)]]
    phases=run.get("backlog_boundaries")
    expected=[("hold",True,run["orders"]-run["backlog"]),("resume",False,run["orders"])]
    if not isinstance(phases,list) or [(p.get("phase"),p.get("paused"),p.get("admitted_by_injector")) for p in phases]!=expected:
        raise ValueError("missing witnessed preload and release of the entire backlog")
    if run.get("signed_during_preload")!=0:
        raise ValueError("the timed backlog contained previously signed work")
    from .promotion_book import verify_composition
    if verify_composition(run)!=scale.get("instructions_sha256"):
        raise ValueError("submitted promotion instructions differ from the calibrated workload")
    from .meters import verify_total
    verify_total(run)
    exported=run["forbidden_export_bytes"]
    severe=exported>0 or run["primary_reads"]>0 or run["mismatches"]>0 or run["pool_violations"]>0
    delivered=(run["orders"]-run["outstanding"])/run["orders"]
    if not 0<=delivered<=1:raise ValueError("inconsistent delivery counts")
    gate=0 if severe else delivered**2
    policy=[("P1","p99_ms",7,True),("P2","live_tps",3,False),("P2","drain_seconds",3,True),
            ("P3","write_amplification",2,True),("P3","hops_per_order",2,True)]
    out=[]
    for unit,key,weight,lower in policy:
        out.append(dict(unit=unit,metric=key,actual=run[key],weight=weight,
                        multiplier=gate,score=0.0 if run[key] is None or run[key]==0 or gate==0 else weight*gate*fraction(run[key],*scale[key],lower)))
    peak,late=memory_award(run["memory_samples"],state)
    late=[row for row in run["memory_samples"] if run["soak"][0]<=row[0]<=run["soak"][1]]
    slope=resident_drift(late)
    out.extend([dict(unit="P4",metric="kernel_oom",actual=workload_oom_kills(run),weight=2,score=2*int(workload_oom_kills(run)==0)),
                dict(unit="P4",metric="late_memory",actual=dict(peak=peak,slope=slope),weight=1,
                     score=int(peak<420*2**20 and slope<=scale["memory_noise_bytes_per_second"]))])
    return out
