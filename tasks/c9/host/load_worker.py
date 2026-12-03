"""Run in the trusted observer container. Time through partner acknowledgement and verify the independent journal."""
from collections import Counter,defaultdict
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from protocol import CandidateFailure, decode
import argparse
import json
import math
from pathlib import Path
import random
import statistics
import time
import sys


class Driver:
    def __init__(self, batch, seed, coordinate=False):
        self.coordinate=coordinate
        self.clients={}
        self.batch=batch
        self.rng=random.Random(seed)
        self.seed=seed
        self.cdf=[sum((i+1)**-1.22 for i in range(n+1)) for n in range(256)]
        self.expected={}
        self.accepted={}
        self.admitted=0
        self.positions=Counter()
        self.journal_truth={}
        self.began={}
        self.replay_sample=[]
        self.bytes=0
        self.phase_timings=defaultdict(list)
        self.live_batch=None
        self.requests_by_batch={}
        self.physical=0
        self.active_ticket=None
        self.pool_violations=0

    def call(self,role,port,op,obj):
        key=(role,port)
        if key not in self.clients:self.clients[key]=HTTPConnection(role,port,timeout=120)
        body=json.dumps(obj,separators=(",",":")).encode()
        conn=self.clients[key]
        before=time.monotonic_ns()
        try:
            conn.request("POST","/v1/"+op,body,{"Content-Type":"application/json"})
            reply=conn.getresponse()
            data=reply.read(8*1024*1024+1)
        except (OSError,HTTPException) as exc:
            self.clients.pop(key,None);conn.close()
            raise CandidateFailure(f"{role} {op} transport: {type(exc).__name__}") from exc
        end=time.monotonic_ns()
        name=role+"/"+op
        self.phase_timings[name].append((end-before)/1e6)
        if self.live_batch is not None:self.requests_by_batch[self.live_batch].append((name,before,end))
        if reply.status!=200:raise CandidateFailure(f"{role} {op} returned {reply.status} {data[:100]!r}")
        if len(data)>8*1024*1024:raise CandidateFailure("oversized response")
        return decode(role,op,data)

    def order(self,i,epoch):
        parent=self.book.original(i)
        if parent is not None:
            from promotion_book import CARRIED
            row={k:parent[k] for k in CARRIED if k in parent}
            merchant=row["merchant_id"]
            self.positions[merchant]+=1
            return {**row,"merchant_sequence":self.positions[merchant],"x_req_dedup_id":f"credit-{i}",
                    "action":"reverse","gross_minor":1+self.rng.randrange(parent["gross_minor"]-1),"ingress_ts":epoch}
        from bisect import bisect_left
        cohort=bisect_left(self.cdf,self.rng.random()*self.cdf[-1])
        merchant=f"Store-{cohort:03}"
        if i%199==0:merchant="EU-Tenant-2"
        elif i%149==0:merchant="EU-Tenant-1"
        elif i%113==0:merchant="Group-A"
        elif i%107==0:merchant="Group-B"
        rider=(i%37==0)
        if rider:
            from oracle import negotiated
            portfolio=sorted(negotiated())
            merchant=portfolio[(i//37)%len(portfolio)]
        self.positions[merchant]+=1
        e={"merchant_id":merchant,"order_ref":f"sale-{i}","merchant_sequence":self.positions[merchant],
           "x_req_dedup_id":f"origin-{i}","market":"EU" if i%3 else "AP","currency":"USD" if i%5 else "EUR",
           "action":"confirm","gross_minor":100+(0 if merchant.startswith("EU-") else self.rng.randrange(20000)),
           "ingress_ts":epoch,"merchant_tier":"enterprise" if i%11==0 else "retail"}
        if rider:
            e["rider_owner"]=merchant;e["contract_volume"]=(i*104729)%1600001
        if i%19==0:e["commission_bps"]=0
        self.book.remember(i,e)
        return e

    def admit(self,events,now,live=False):
        begin=time.monotonic_ns()
        if live:
            self.live_batch=begin
            self.requests_by_batch[begin]=[]
        receipts=self.call("gateway",8080,"orders",{"now":now,"orders":events})["receipts"]
        if len(receipts)!=len(events):raise CandidateFailure("missing gateway receipts")
        for e,key in zip(events,receipts,strict=True):
            if live:self.began[key]=begin
            if key in self.accepted:raise CandidateFailure("gateway receipt reused across independent orders")
            self.accepted[key]=e
            self.admitted+=1
            if len(self.replay_sample)<96 and e["ingress_ts"]>=self.replay_from:self.replay_sample.append((e,key))

    def prepare_truth(self):
        # The independent cash oracle runs after the last timed close. In particular,
        # it cannot introduce a pause between gateway acceptance and the next service tick.
        from oracle import settle
        for key,e in self.accepted.items():
            amounts=settle(e)
            expected={**amounts.remittance(),"receipt_key":key,"customer":e["merchant_id"],"sequence":e["merchant_sequence"],
                      "origin":e["market"],"format":"current" if e["merchant_id"]=="Group-A" and e["market"]=="EU" and e["ingress_ts"]>=120000 else "legacy"}
            self.expected[key]=expected
            self.journal_truth[key]=(e["merchant_id"],e["ingress_ts"],e["merchant_sequence"],
                                     amounts.cleared,amounts.fee,e["order_ref"])
            self.bytes+=len(json.dumps(e,separators=(",",":")).encode())

        self.accepted.clear()

    def flush(self,now,size):
        opts={"now":now,"limit":size,"fleet_mode":"bulk-v2"}
        self.call("orders",8082,"pump",opts)
        self.call("ledger",8084,"publish",opts)

    def check_ledger(self,signed):
        # A transaction still waiting at ingress can legitimately be absent everywhere.
        # A cash voucher without journal backing, or a statement at the wrong amount, cannot.
        seen=set();cursor=0;errors=0;rows_read=0
        totals={(customer,epoch//86400):[0,0,0] for customer,epoch,*_ in self.journal_truth.values()}
        while True:
            entries=self.call("ledger",8084,"changes",{"after":cursor,"limit":1024})["entries"]
            if not entries:break
            rows_read+=len(entries)
            if len(entries)>1024 or rows_read>len(self.journal_truth)+1024:
                raise CandidateFailure("journal exceeds the supplied workload")
            for row in entries:
                next_cursor=row.get("position")
                if type(next_cursor) is not int or next_cursor<=cursor:
                    raise CandidateFailure("non-advancing journal page")
                cursor=next_cursor
                key=row["journal_ref"]
                if key in seen or key not in self.journal_truth:
                    errors+=1
                    continue
                seen.add(key)
                wanted=self.journal_truth[key]
                actual=tuple(row.get(k) for k in ("cohort","effective_at","source_position","gross_atoms","fee_atoms","booking_ref"))
                if actual!=wanted:errors+=1
                account,epoch,_,gross,fee,_=wanted
                target=totals[account,epoch//86400]
                target[0]+=gross
                target[1]+=fee
                target[2]+=1
        errors+=len(signed-seen)
        for (account,day),(gross,fee,count) in totals.items():
            view=self.call("report",8085,"statement",{"account":account,"first_day":day,"end_day":day+1})
            if (view["gross"],view["fee"],view["net"],view["movements"])!=(gross,fee,gross-fee,count):
                errors+=1
        return errors

    def verify(self):
        file=Path("/witness/receipts.jsonl")
        seen=set();errors=0;last={}
        with file.open() as stream:
            for line in stream:
                d=json.loads(line)
                key=d.get("receipt_key")
                if key in seen or self.expected.get(key)!=d:errors+=1
                if d.get("sequence",0)<=last.get(d.get("customer"),0):errors+=1
                last[d.get("customer")]=d.get("sequence",0)
                seen.add(key)
        errors+=self.check_ledger(seen)
        return {"distinct_signed":len(seen),"outstanding":len(self.expected.keys()-seen),"mismatches":errors}

    def treasury_cycle(self,tick):
        if self.active_ticket is not None:
            release=self.call("ledger",8084,"sweep",{"operation":f"sweep-{tick}","ticket":self.active_ticket})
            if release.get("released")!=3:self.pool_violations+=1
        ticket=f"daily-{tick}"
        result=self.call("orders",8082,"reserve",{"pool":"peak","ticket":ticket,"merchant":"Group-A","units":3})
        self.active_ticket=ticket
        state=self.call("ledger",8084,"pool",{"pool":"peak"})
        if result.get("accepted") is not True or state!={"funded":19,"available":16,"reserved":3,"outstanding":3}:
            self.pool_violations+=1

    def boundary(self, name):
        if self.coordinate:
            print(json.dumps({"phase_request":name,"admitted":self.admitted}),flush=True)
            if json.loads(sys.stdin.readline())!={"ack":name}:
                raise RuntimeError("load-controller boundary mismatch")

    def run(self,n,backlog):
        if not 0<backlog<n:raise ValueError("invalid workload split")
        self.call("ledger",8084,"fund",{"pool":"peak","units":19})
        from promotion_book import FEBRUARY,PromotionBook,reconcile
        live=n-backlog
        self.book=PromotionBook(n,live,self.seed)
        self.replay_from=FEBRUARY-86400
        clearing=FEBRUARY+119+36*3600
        begin=time.perf_counter()
        for start,end,clock in self.book.windows(0,live,self.batch):
            orders=[self.order(i,self.book.clock(i)) for i in range(start,end)]
            self.admit(orders,clock,live=True);self.flush(clock,len(orders))
            self.live_batch=None
            if (start//self.batch)%64==0:self.treasury_cycle(start)
        steady=time.perf_counter()-begin
        self.boundary("hold")
        for start,end,clock in self.book.windows(live,n,512):
            orders=[self.order(i,self.book.clock(i)) for i in range(start,end)]
            self.admit(orders,clock)
        drain_start=time.monotonic_ns()
        self.boundary("resume")
        resumed=time.monotonic_ns()
        for start in range(0,backlog,256):self.flush(clearing,min(256,backlog-start))
        drain=(time.monotonic_ns()-drain_start)/1e9
        composition=reconcile(self.accepted)
        if composition["partial_returns"]!=n//5 or composition["sales"]!=n-n//5:
            raise RuntimeError("incorrect submitted promotion population")
        self.prepare_truth()
        verification=self.verify()
        # Only the external counterpart can issue these completion times. The participant's
        # publish response can precede durable acceptance or claim work which never arrived.
        latencies={}; last_signature=0; last_backlog_signature=0; preload_signatures=0
        from contextlib import nullcontext
        signature_file=Path("/witness/signing-times.jsonl")
        with (signature_file.open() if signature_file.exists() else nullcontext(())) as stream:
            for raw in stream:
                mark=json.loads(raw)
                for key in mark["keys"]:
                    if key in self.expected and key not in self.began:
                        last_backlog_signature=max(last_backlog_signature,mark["at_ns"])
                        preload_signatures+=int(mark["at_ns"]<drain_start)
                    if key in self.began and key not in latencies:
                        latency=(mark["at_ns"]-self.began[key])/1e6
                        if latency<0:raise RuntimeError("incompatible timing clocks")
                        latencies[key]=latency
                        last_signature=max(last_signature,mark["at_ns"])
        drain=max(drain,(last_backlog_signature-drain_start)/1e9) if last_backlog_signature else None
        lat=sorted(latencies.values())
        missing=live-len(lat)
        rank=math.ceil(.99*live)
        p99=lat[rank-1] if rank<=len(lat) else None
        if last_signature:
            steady=max(steady,(last_signature-min(self.began.values()))/1e9)
        soak_start=time.monotonic()
        for cycle in range(24):
            subset=self.replay_sample[cycle%4::4]
            if not subset:continue
            reassigned=self.call("gateway",8080,"orders",{"now":clearing+1,"orders":[e for e,key in subset]})["receipts"]
            if reassigned!=[key for e,key in subset]:verification["mismatches"]+=1
            self.flush(clearing+1,len(subset))
            time.sleep(.25)
        soak_end=time.monotonic()
        # A repeat which reopens or double-posts an old order is visible to the independent observer.
        after=self.verify()
        verification["mismatches"]=max(verification["mismatches"],after["mismatches"])
        verification["outstanding"]=max(verification["outstanding"],after["outstanding"])

        diagnostics={}
        for name,items in self.phase_timings.items():
            values=sorted(items)
            diagnostics[name]={"calls":len(values),"median_ms":statistics.median(values),
                               "p99_ms":values[math.ceil(.99*len(values))-1],"max_ms":values[-1]}
        from signing_latency import tail_profile
        profile=tail_profile(self.requests_by_batch,self.began,latencies)
        return {"promotion_book":composition,"signing_tail":profile,"boundary_times":diagnostics,"consumer_resume_ack_ms":(resumed-drain_start)/1e6,"signed_during_preload":preload_signatures,"orders":n,"live_orders":live,"backlog":backlog,"batch":self.batch,
                "pool_violations":self.pool_violations,"logical_bytes":self.bytes,"p99_ms":p99,"p50_ms":statistics.median(lat) if lat else None,"unwitnessed_live_orders":missing,
                "live_tps":len(lat)/steady,"drain_seconds":drain,"soak":[soak_start,soak_end],**verification}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--orders",type=int,default=100000)
    p.add_argument("--backlog",type=int,default=50000);p.add_argument("--live-batch",type=int,default=24)
    p.add_argument("--coordinate-backlog",action="store_true")
    p.add_argument("--seed",type=int,default=17217)
    args=p.parse_args()
    driver=Driver(args.live_batch,args.seed,args.coordinate_backlog)
    try:
        result=driver.run(args.orders,args.backlog)
        result["workload_status"]="complete"
    except CandidateFailure as exc:
        result={"orders":args.orders,"backlog":args.backlog,"workload_status":"application_failed",
                "error":str(exc),"admitted_before_failure":driver.admitted,"logical_bytes":driver.bytes or sum(len(json.dumps(e,separators=(",",":")).encode()) for e in driver.accepted.values()),
                "pool_violations":driver.pool_violations}
    print(json.dumps(result,allow_nan=False))
