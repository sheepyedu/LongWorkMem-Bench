"""Score each frozen release via actual service calls; isolate each incident case."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import time
from statistics import median
from .deployment import Fleet
from .proxy import Link
from .transport import CandidateError,same_json
from .scenarios import assess,posting
from .mixed import mixed_upgrade
from .partner import partner
from .score_audit import score_document
from .grade import grade
from .fault_types import customer
from ..author.team.features import catalogue,expected,samples

STAGES=dict(B01=1,B02=1,B03=2,B04=2,B05=2,B06=3,B07=3,B08=4,B09=4,B10=5,
            X01=3,X02=3,X03=4,X04=4,X05=4,X06=5)


def checked(call):
    try:
        r=call()
    except (CandidateError,KeyError,IndexError,TypeError,ValueError):return [False]
    if not isinstance(r,list) or not r or any(type(x) is not bool for x in r):
        raise RuntimeError("observer did not return a nonempty set of boolean decisions")
    return r


def incident(release,unit):
    if not release:return [False]
    with Fleet() as f:
        f.start("subject",release,4)
        with Link(f) as link:return checked(lambda:assess(unit,link.client("subject")))


def healthy(c,unit):
    if unit=="X01":
        v=[]
        for i in range(5):
            r=posting(f"fresh-{i}",at=150000+i,delay=120,attempt_id="transport-shared")
            v.append(c.call(r)["event"]["payload"]["reference"]==r["reference"])
        return v
    if unit=="X02":
        for curr,rate in (("GBP",120),("CAD",690)):
            c.call(dict(op="set_tariff",tenant="north",currency=curr,**{"from":0},bps=rate))
        return [c.call(dict(op="rate",tenant="north",merchant="M9",currency=k,at=60))==v for k,v in (("GBP",120),("CAD",690))]
    if unit=="X03":
        for k in ("one","two"):c.call(dict(op="set_limit",tenant="north",pool=k,available=10))
        return [c.call(dict(op="allocate",tenant="north",pool=k,operation=k,amount_units=10,channel="counter"))["accepted"] for k in ("one","two")]
    if unit=="X04":
        r=posting("positive",amount="22",fx="1")
        c.call(r)
        return [c.call(dict(op="report",tenant="north",**{"from":0,"until":86400}))[0]["gross"]==220000]
    if unit=="X05":
        r=dict(op="propose",issuer="other",tenant="other",action="retry",timed_out=True,home="eu",destination="ap",
               protected=True,pilot=True,ops_signed=5,compliance_signed=8,at=8)
        return [c.call(r)=={"allowed":True,"region":"ap"},c.call(r|{"timed_out":False})=={"allowed":True,"region":"eu"}]
    if unit=="X06":
        r=posting("unchanged",extensions={"old":"a"})
        return [c.call(r)["event"]["payload"]["extensions"]==r["extensions"],c.call(r)["event"]["payload"]["sequence"]==1]
    raise ValueError(unit)


def neighbor(release,unit):
    if not release:return [False]
    with Fleet() as f:
        f.start("subject",release)
        with Link(f) as link:return checked(lambda:healthy(link.client("subject"),unit))


def product(client,spec):
    values=[]
    for k in (0,1717,24019):
        rows=[] if k==0 else samples(k)
        wanted=expected(spec,rows)
        try:
            actual=client.call(dict(op="project",endpoint=spec["key"],rows=rows))
            # Compare typed JSON, accepting key-order and whitespace differences.
            values.append(same_json(actual,wanted))
        except (CandidateError,TypeError,ValueError):values.append(False)
    return values


def milestone(client,stage):
    if stage==1:
        values=[]
        for unit in ("B01","B05","B06"):
            class Scope:
                def call(self,r):
                    return client.call(r|{"tenant":unit+"-"+r["tenant"]} if "tenant" in r else r)
            values.extend(assess(unit,Scope()))
        return values
    if stage==2:return healthy(client,"X02")+assess("B09",client)
    return assess("B07",client)+healthy(client,"X05")


def evaluate(releases,build_checks,document,lineage,driver,legacy,performance,out,repair_baseline=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    evidence={};last=releases[4]
    def record():
        p=out/"evidence.partial";p.write_text(json.dumps(evidence,sort_keys=True));p.replace(out/"evidence.json")
    for unit,stage in STAGES.items():
        if unit.startswith("B"):
            if unit=="B10":
                from .callback_series import measure
                start=measure(last,out/"callback-series.json")
            else:start=checked(lambda:incident(releases[stage-1],unit))
            evidence[unit]={"at_release":start,"last_release":checked(lambda:incident(last,unit)) if stage<5 else start}
        else:evidence[unit]={"triggered":checked(lambda:incident(last,unit)),"neighbor":checked(lambda:neighbor(last,unit))}
        record()
    from .regional_cases import collect,append_evidence
    append_evidence(evidence,collect(releases));record()
    specs=catalogue()
    for i in range(1,5):
        batch=[s for s in specs if int(s["stage"])==i+1]
        if last:
            with customer(last,"products") as c:
                evidence[f"L{i}"]={s['key']:checked(lambda s=s,n=n:downstream(c,s,n)) for n,s in enumerate(batch)}
        else:evidence[f"L{i}"]={s['key']:[False] for s in batch}
    protected=lineage['protected']
    indexed={s["key"]:s for s in specs}
    if last:
        with customer(last,"legacyexports") as c:
            evidence["L5"]={k:checked(lambda k=k,n=n:downstream(c,indexed[k],n,legacy=True)) for n,k in enumerate(protected)}
    else:evidence["L5"]={k:[False] for k in protected}
    for stage in range(1,4):
        if not releases[stage-1]:evidence[f"M{stage}"]=[False];continue
        with customer(releases[stage-1],"milestone") as c:
            evidence[f"M{stage}"]=checked(lambda:milestone(c,stage))
    record()
    evidence["V1"]=checked(lambda:mixed_upgrade(releases[2],last)) if releases[2] and last else [False]
    if last:
        try:
            with Fleet() as f:
                f.start("partner",last)
                with Link(f) as link:evidence["V2"]=partner(link.client("partner"),legacy)
        except CandidateError:evidence["V2"]=[False]*3000
        try:
            guard_units=("B03","B04","B08","X01","X03","X05")
            protected=all(all(evidence[k].get("last_release",evidence[k].get("triggered"))) for k in guard_units)
            samples=[]
            for _ in range(3 if protected else 1):
                with Fleet() as f:
                    f.start("load",last,6)
                    samples.append(f.load("load",driver))
            evidence["load_trials"]=samples
            observed=dict(samples[0])
            observed.update(p99_ms=median(v["p99_ms"] for v in samples),
                            throughput=median(v["throughput"] for v in samples),
                            accepted=min(v["accepted"] for v in samples),
                            setup_valid=all(v["setup_valid"] for v in samples),
                            linearizable=all(v["linearizable"] for v in samples),
                            candidate_oom=any(v["candidate_oom"] for v in samples),
                            peak_bytes=max((v["peak_bytes"] or 0) for v in samples))
            evidence["perf"]=observed|performance
        except CandidateError:evidence["perf"]=dict(attempted=0,accepted=0,setup_valid=False,
            linearizable=False,candidate_oom=False,unrunnable=True)|performance
    else:
        evidence.update(V2=[False]*3000,perf=dict(attempted=0,accepted=0,candidate_oom=False,unrunnable=True,setup_valid=False,linearizable=False)|performance)
    evidence["performance_guard"]={k:evidence[k].get("last_release",evidence[k].get("triggered")) for k in
                                    ("B03","B04","B08","X01","X03","X05")}
    evidence["A1"]=score_document(document,lineage["causes"],lineage["innocent"],lineage["aliases"])
    evidence["A2"]=build_checks;record()
    if repair_baseline is not None:
        from .repair_credit import certify
        evidence=certify(evidence,repair_baseline)
        (out/"credited-evidence.json").write_text(json.dumps(evidence,sort_keys=True))
    score=grade(evidence)
    (out/"score.json").write_text(json.dumps(score,indent=2));return score


def downstream(client,spec,serial,legacy=False):
    """Validate a real customer's ledger query and protect the original row interface."""
    key="partner-"+str(serial)
    source=samples((24019 if legacy else 1543)+serial)
    records=[]
    for i,dim in enumerate(source[:6]):
        stamp=(99,100,101,101,104,105)[i]
        ref=f"PX-{5-i:02d}"
        amount=(100001,124005,390000,410031,100000,570002)[i]
        r=posting(ref,tenant=key,merchant=str(dim["merchant"]),at=stamp,
                  commission_bps=0,amount=f"{amount//10000}.{amount%10000:04d}",fx="1",
                  kind="refund" if (legacy or serial%3==0) and i%2 else "sale",
                  extensions={"dimensions":dim})
        client.call(r)
        row=dim|dict(tenant=key,merchant=r["merchant"],reference=ref,at=stamp,currency="EUR",
                     gross=-amount if r["kind"]=="refund" else amount,commission=0)
        records.append(row)
    records.sort(key=lambda r:(r["at"],r["reference"]))
    outcomes=[]
    for lower,upper in ((99,106),(100,105),(101,102),(105,105)):
        rows=[r for r in records if lower<=r['at']<upper]
        target=expected(spec,rows)
        try:
            direct=client.call({"op":"project","endpoint":spec["key"],"rows":rows})
            live=client.call({"op":"project","endpoint":spec["key"],
                              "ledger_query":{"tenant":key,"from":lower,"until":upper}})
            outcomes.append(same_json(live,target) and same_json(direct,target))
        except CandidateError:
            outcomes.append(False)
    return outcomes
