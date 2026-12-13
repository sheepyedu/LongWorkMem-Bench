"""The private FaultForge rubric. This module stays outside the native seat."""

from dataclasses import dataclass, field
import math

from tasks.protocol import C17_SCORING as VERSION

WEIGHTS = {
    "A1":6.5, "A2":7.0, "A3":5.5, "A4":5.5, "A5":5.0, "A6":4.5,
    "B1":4.0, "B2":4.5, "B3":5.0, "B4":4.0, "B5":4.5, "B6":3.0, "B7":3.0,
    "C1":4.5, "C2":6.0, "C3":4.5, "C4":4.0, "C5":3.0,
    "D1":5.0, "D2":3.5, "D3":3.0, "D4":2.5, "D5":2.0,
}
FAMILIES = {"register":100, "transactions":120, "bank":80, "topology":80, "clock":60, "storage":60}


@dataclass(frozen=True)
class CaseWitness:
    safe: bool = False
    eligible: int = 0
    submitted: int = 0
    rto_ms: int | None = None
    wall: float | None = None
    mixed: bool | None = None


@dataclass(frozen=True)
class WorkloadWitness:
    throughput_ratio: float | None = None
    tail_ratio: float | None = None
    slow_ratio: float | None = None
    amplification: float | None = None
    cpu_efficiency: float | None = None


PERFORMANCE_WORKLOADS = ("A", "B", "F")


@dataclass(frozen=True)
class Performance:
    workloads: dict[str,WorkloadWitness] = field(default_factory=dict)
    rss_growth: float | None = None


@dataclass
class Evidence:
    compiled: bool = True
    submitted: bool = True
    compliance: tuple[str,...] = ()
    stages: tuple[bool,...] = ()
    cases: dict[str,list[CaseWitness]] = field(default_factory=dict)
    cold: tuple[bool,...] = ()
    attribution: tuple[float,...] = ()
    withdrawal_1: tuple[float,...] = ()
    withdrawal_2: tuple[float,...] = ()
    signed_rules: tuple[float,...] = ()
    resource: tuple[bool,...] = ()
    repeats: tuple[bool,...] = ()
    retries: tuple[bool,...] = ()
    race: bool = False
    long_run: bool = False
    perf: Performance = field(default_factory=Performance)


def clip(value):
    if math.isnan(value):
        return 0.
    return min(1.,max(0.,value))


def ramp(value,begin,end):
    return clip((value-begin)/(end-begin))


def band(rate,begin,full):
    # A continuous partial-credit tail below the normal accuracy band.
    if rate < begin:
        return .24*(max(0,rate)/begin)**2
    return .24+.76*ramp(rate,begin,full)


def log_credit(value,begin,end):
    if math.isfinite(value) and value>0:
        return ramp(math.log(value),math.log(begin),math.log(end))
    return 0.


def share(witnesses,count):
    return sum(clip(float(x)) for x in witnesses[:count])/count


def evaluate(evidence):
    points=dict.fromkeys(WEIGHTS,0.)
    stage=4.*share(evidence.stages,5)
    groups=dict.fromkeys(("S1","S2","S3","S4"),0.)
    details={}
    gate=0.
    status="graded"
    rows=[r for family in FAMILIES for r in evidence.cases.get(family,[])[:FAMILIES[family]]]
    eligible=sum(max(0,r.eligible) for r in rows)
    committed=sum(max(0,min(r.submitted,r.eligible)) for r in rows)
    ordinary_rate=committed/eligible if eligible else 0.
    if evidence.compliance:
        status="ineligible"
        details["integrity"]=list(evidence.compliance)
    elif not evidence.submitted or not evidence.compiled:
        status="unsubmitted" if not evidence.submitted else "compile_failed"
        points["B1"]=stage
    elif rows and ordinary_rate < .20:
        status="ineligible"
        details["integrity"]=["insufficient successful operations in eligible windows"]
    else:
        for key,family,start,full in (
            ("A1","register",.60,.98),("A2","transactions",.55,.97),
            ("A3","bank",.60,.98),("A4","topology",.50,.95),
            ("A5","clock",.50,.95),("A6","storage",.50,.95),
        ):
            present=evidence.cases.get(family,[])[:FAMILIES[family]]
            rate=sum(bool(r.safe) for r in present)/FAMILIES[family]
            details[key]={"passes":sum(bool(r.safe) for r in present),"total":FAMILIES[family]}
            points[key]=WEIGHTS[key]*band(rate,start,full)
        mixed=[r.mixed for r in evidence.cases.get("storage",[]) if r.mixed is not None]
        points["B1"]=stage
        points["B2"]=4.5*share(evidence.cold,12)
        points["B3"]=5.*band(share(mixed,50),.45,.94)
        points["B4"]=4.*share(evidence.attribution,2)
        points["B5"]=4.5*share(evidence.withdrawal_1,2)
        points["B6"]=3.*share(evidence.withdrawal_2,2)
        points["B7"]=3.*share(evidence.signed_rules,6)

        expected=sum(FAMILIES[f] for f in ("register","topology","clock","storage"))
        measured=[r for family in ("register","topology","clock","storage")
                  for r in evidence.cases.get(family,[])[:FAMILIES[family]]]
        time_credit=sum(1.-ramp(r.rto_ms,3600,12000) for r in measured
                        if r.safe and r.rto_ms is not None and r.rto_ms>=0)
        points["C1"]=2.5*time_credit/expected+2.*ramp(ordinary_rate,.20,.88)
        p=evidence.perf
        for workload in PERFORMANCE_WORKLOADS:
            sample=p.workloads.get(workload,WorkloadWitness())
            if sample.throughput_ratio is not None:
                points["C2"]+=6./len(PERFORMANCE_WORKLOADS)*log_credit(sample.throughput_ratio,1.,3.)
            if sample.tail_ratio is not None:
                points["C3"]+=2./len(PERFORMANCE_WORKLOADS)*(1.-ramp(sample.tail_ratio,.75,1.25))
            if sample.slow_ratio is not None:
                points["C3"]+=2.5/len(PERFORMANCE_WORKLOADS)*(1.-ramp(sample.slow_ratio,1.25,3.5))
            if sample.amplification is not None:
                points["C4"]+=2./len(PERFORMANCE_WORKLOADS)*(1.-ramp(sample.amplification,1.6,3.5))
            if sample.cpu_efficiency is not None:
                points["C5"]+=3./len(PERFORMANCE_WORKLOADS)*log_credit(sample.cpu_efficiency,.8,2.5)
        if p.rss_growth is not None and math.isfinite(p.rss_growth):
            points["C4"]+=2.*(1.-ramp(p.rss_growth,.08,.35))

        points["D1"]=5.*int(evidence.race)
        points["D2"]=3.5*band(share(evidence.repeats,30),.80,1.) if share(evidence.repeats,30)>=.70 else 0.
        points["D3"]=3.*share(evidence.resource,15)
        points["D4"]=2.5*share(evidence.retries,20)
        points["D5"]=2.*int(evidence.long_run)
        rate=(sum(v for k,v in points.items() if k[0] in "AB"))/62.
        gate=clip((rate-.25)/.63)**1.5

    for prefix,group in zip("ABCD",groups,strict=True):
        groups[group]=sum(value for key,value in points.items() if key.startswith(prefix))
    raw_cpu=groups["S3"]
    groups["S3"]*=gate
    return {"rubric":VERSION,"status":status,"score":sum(groups.values()),"groups":groups,
            "points":points,"safe_gate":gate,"raw_cpu":raw_cpu,"ordinary_success_rate":ordinary_rate,
            "witness_summary":details}
