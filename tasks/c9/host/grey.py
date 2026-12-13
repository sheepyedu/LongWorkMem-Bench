"""Staging traffic and operational observations. No grading code or scoring weights enter this path."""
from hashlib import sha256
import json
from math import ceil
import random
from statistics import median
import time
from .cluster import Cluster
from .flow import admission,Line
from .protocol import CandidateFailure


def reconciles(statement,accounts):
    # The journal stores credit legs negative. Both sides measure accounting atoms.
    return (statement["gross"],statement["fee"],statement["net"]) == (
        accounts.get("clearing",0),-accounts.get("commission",0),-accounts.get("merchant",0))


def stage_preview(image,stage,session,request_id,archive=False):
    # Independent shadow traffic; never drive a hidden scoring fixture to answer a desk request.
    entropy=int.from_bytes(sha256(f"shadow-v1/{stage}".encode()).digest()[:8],"big")
    rng=random.Random(entropy)
    responses=[];lat=[];failed=0;issued=0;cutoff_errors=0;cutoff_mismatches=0
    alerts={}
    def alert(kind, operation, at):
        bucket=alerts.setdefault((kind,operation), {"kind":kind,"operation":operation,
                "first_observed_at":at,"occurrences":0})
        bucket["occurrences"]+=1
    base=stage*150000
    lanes,per_lane=(24,30) if archive else (12,12)
    stride=250000//(lanes*per_lane)
    with Cluster({role:image for role in Cluster.names}) as c:
        c.wait_ready("gateway")
        line=Line(c)
        def observe(category,t,key,event):
            return session.observe(stage,category,t,key,{"shadow_run":request_id,**event})
        for lane in range(lanes):
            account=("EU-Tenant-1","EU-Tenant-2","Group-A","Group-B")[lane%4]
            market="EU" if lane%3 else "AP"
            for j in range(per_lane):
                index=lane*per_lane+j
                t=base+index*stride
                action="reverse" if j in (6,10) else "confirm"
                order=admission(account,index+1,market=market,action=action,currency="USD" if j%4==0 else "EUR",
                    order_ref=f"clear-{stage}-{lane}-{j if action=='confirm' else j-2}",
                    x_req_dedup_id=f"adv-{stage}-{index}",gross_minor=rng.randrange(1,25000),ingress_ts=t)
                if j in (1,6):order["commission_bps"]=0
                if stage==1:
                    order.update(currency="EUR",action="confirm",gross_minor=10000*(1+index%5),merchant_tier="retail")
                    order.pop("commission_bps",None)
                    if index==51:order.update(commission_bps=0)
                    if index==97:order.update(action="reverse",order_ref="clear-1-8-0")
                    if index==lanes*per_lane-1:order.update(currency="USD",gross_minor=6)
                ts=time.monotonic()
                start={"caller":"merchant-adapter","operation":"submit","input":order}
                key=order["x_req_dedup_id"]
                operation="gateway admission"
                try:
                    ref=line.admit(order,t)
                    observe("trace_slice",t,key,{**start,"accepted":ref})
                    operation="booking inbox"
                    pump=line.request("orders","pump",{"now":t+(900 if j%3 else 0),"limit":32})
                    observe("trace_slice",t+1,key,{"caller":"booking-inbox","operation":"consume","segment_code":account,
                        "booking_uuid":order["order_ref"],"carrier_trace":ref,"result":pump})
                    operation="journal publication"
                    posted=line.request("ledger","publish",{"limit":16})
                    for hold in posted.get("deferred",[]):
                        alert("voucher deferred",operation,t)
                        observe("partner_reject",t+2,account,{"origin":market,"batch":lane,"advice":hold})
                    issued+=1
                except CandidateFailure as exc:
                    failed+=1
                    alert("request failed",operation,t)
                    observe("partner_reject",t+2,account,{"origin":market,"batch":lane,"client_observation":str(exc)[:350],"ticket":key})
                lat.append((time.monotonic()-ts)*1000)
            t=base+((lane+1)*per_lane-1)*stride
            try:
                movements=line.request("ledger","changes",{"after":lane*per_lane,"limit":per_lane})["entries"]
                for m in movements:
                    observe("trace_slice",t,m["journal_ref"],{"caller":"settlement-publication","note":"closing excerpt","entry":m})
                by_day=line.statement(account,t//86400,t//86400+1)
                primary=line.balance(account,t//86400*86400,(t//86400+1)*86400)
                if not reconciles(by_day,primary):
                    cutoff_mismatches+=1
                    alert("reported amounts disagree with control accounts","statement reconciliation",t)
                responses.append({"business_area":account,"day":t//86400,"statement":by_day,"journal_total":primary})
                observe("trace_slice",t,account,{"source":"close-monitor","statement":by_day,"control_account":primary})
            except CandidateFailure as exc:
                cutoff_errors+=1
                alert("period close unavailable","statement reconciliation",t)
                observe("trace_slice",t,account,{"source":"close-monitor","unavailable":str(exc)[:350]})
        for raw in c.observations("cache"):
            observe("cache_sample",base+149999,raw.get("tenant",""),raw)
        for raw in c.observations("dbguard"):
            observe("db_audit",base+149999,raw.get("peer",""),raw)
        observed=c.observations("publish")
        # The DB audit explicitly distinguishes an empty observed count from a failed tap.
        observe("db_audit",base+149999,"report",{"probe":"report-primary","connection_observations":len(c.observations("dbguard")),
                                                "independent_publisher_observations":len(observed)})
        if stage>=4:
            try:
                lock_observations(line,c,stage,base+148000,observe)
            except CandidateFailure as exc:
                observe("lock_graph",base+148000,"shadow-reserve",{"sample_unavailable":str(exc)[:350]})
        receipt_count=len(c.partner_records())
        services={}
        for role in c.names:
            try:
                c.query(role,"/health")
                health="responding"
            except CandidateFailure:
                health="unavailable"
                alert("probe failed",role,base+(lanes*per_lane-1)*stride)
            services[role]={"build":"succeeded","health":health}
    latest=(f"The last successful statement reported {responses[-1]['statement']['movements']} movements."
            if responses else "The statement service returned no usable period close.")
    lat.sort()
    return {"traffic":{"submitted":lanes*per_lane,"request_sequences_completed":issued,"requests_with_errors":failed,
                       "request_sequence_error_rate":failed/(lanes*per_lane),"signed_vouchers":receipt_count,
                       "p50_ms":round(median(lat),2),"p99_ms":round(lat[ceil(.99*len(lat))-1],2)},
            "period_closes":{"checked":len(responses),"unavailable":cutoff_errors,"mismatched":cutoff_mismatches,
                             "reconciled":len(responses)-cutoff_mismatches},
            "alerts":list(alerts.values()),"services":services,
            "news":[{"from":"Statement desk","subject":"Day-end sample","body":
                    f"Reviewed {len(responses)} cutoffs. {cutoff_mismatches} disagreed with control accounts and {cutoff_errors} were unavailable. {latest}"},
                    {"from":"Counterparty liaison","subject":"Receipt tally","body":f"The counterpart journal holds {receipt_count} signed vouchers for this staging run."}]}


def lock_observations(line,c,stage,epoch,observe):
    line.request("ledger","fund",{"pool":"shadow-reserve","units":20})
    for i in range(8):
        line.request("orders","reserve",{"pool":"shadow-reserve","merchant":"Elm","units":1,"ticket":f"hold-{i}"})
    calls=[]
    for i in range(8):
        calls.extend([("orders","reserve",{"pool":"shadow-reserve","merchant":"Elm","units":1,"ticket":f"hold-next-{i}"}),
                      ("ledger","sweep",{"ticket":f"hold-{i}","operation":f"close-{i}"})])
    results=c.parallel(calls)
    for (role,route,body),result in zip(calls,results,strict=True):
        observe("lock_graph",epoch,role,{"caller":role,"operation":route,"ticket":body["ticket"],"http":result["status"],
                "elapsed_ms":round(result["ns"]/1e6,3),"sampled_result":result.get("body",result.get("error",""))[:250]})
