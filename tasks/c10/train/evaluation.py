"""Score actual release executables by signed monetary components and durable effects."""
import json
import subprocess
import uuid
from collections import defaultdict
from pathlib import Path
from statistics import fmean
from tasks.flagship.measurement import observer_docker
from ..host.transport import same_json,decode,CandidateError
from . import terms as T
from .oracle import quote,cutover

STAGE_WEIGHTS=(4,10,12,13,15)
DURABLE={"original":3,"retry":3,"collection":3,"restart":2,"rollback":3}
CASES=("invoice","reversal","amendment","transfer")


def inputs(stage,profile="private client book"):
    # Each live contract is exercised on both channels. Single-field cutovers, old
    # promises and the independent peer use distinct, repeatable client workloads.
    for i,port in enumerate(T.PORTS):
        for j,product in enumerate(T.PLANS):
            for k,lane in enumerate(T.LANES):
                r=T.rng(profile,stage,port,product,lane)
                peer=T.PORTS[(i+r.randrange(1,len(T.PORTS)))%len(T.PORTS)]
                for group in (("current","return") if stage==1 else ("current","prior","edge-before","edge-at","return") if stage==2 else ("current","prior","edge-before","edge-at","return","amended","relayed")):
                    line=T.LINES[(i+j+k)%6];boundary=cutover(stage,port,product,line,lane) if stage>1 else 0
                    day=(stage-1)*100+25
                    if group.startswith("edge-"):day=boundary-(group=="edge-before")
                    if group=="prior":day=r.randrange(0,(stage-1)*100)
                    case={"return":"reversal","amended":"amendment","relayed":"transfer"}.get(group,"invoice")
                    booked=r.randrange(0,max(day,1)) if group in ("return","amended","relayed") else day
                    yield group,dict(op="commercial",account=port,peer=peer,product=product,channel=lane,
                        units=r.randrange(50,11000),case=case,posted_day=day,booked_day=booked)


def worker_args(release,volume):
    # Separately establish that Docker created and ran the worker. A broken
    # daemon, observer connection or observation deadline cannot become a zero.
    return ["--interactive","--read-only","--network","none","--cap-drop","ALL",
          "--security-opt","no-new-privileges","--user","65534:65534","--cpus","2","--memory","512m",
          "--pids-limit","80","--tmpfs","/tmp:size=12m","-v",str(Path(release).resolve())+":/release:ro",
          "-v",volume+":/store","--entrypoint","/release/dispatch","lwm-chaos:dev","/store/board.sqlite"]


def execute(release,requests,volume):
    if release is None:return [None]*len(requests)
    cli=observer_docker()
    args=worker_args(release,volume)
    name=subprocess.check_output([*cli,"create",*args],text=True).strip()
    payload=b"".join(json.dumps(v,separators=(',',':')).encode()+b"\n" for v in requests)
    try:
        p=subprocess.run([*cli,"start","--attach","--interactive",name],input=payload,capture_output=True,timeout=180)
        state=json.loads(subprocess.check_output([*cli,"inspect","--format","{{json .State}}",name]))
        if state["Status"]!="exited" or state["Error"] or p.returncode!=state["ExitCode"]:
            raise RuntimeError("worker execution could not be confirmed")
        lines=p.stdout.splitlines()
        if len(lines)!=len(requests):
            # Replies have no request identifiers. Never shift a later price into
            # an earlier request. Retry in small, independently framed batches.
            if len(requests)==1:return [None]
            if any(r["op"]!="commercial" for r in requests):
                raise RuntimeError("mutable operations require individually framed requests")
            mid=len(requests)//2
            return execute(release,requests[:mid],volume)+execute(release,requests[mid:],volume) if lines else [None]*len(requests)
        rows=[]
        for line in lines:
            try:rows.append(decode(line,exact_integers=True))
            except CandidateError:rows.append(None)
        return rows
    finally:
        subprocess.run([*cli,"rm","-f",name],check=True,capture_output=True)


def quote_lines(release,cases,volume,receipt):
    # Keep the fixed population and each cell's denominator. In every operation
    # group two existing quotes now arrive successively on an open connection.
    from hashlib import sha256
    from .live_lines import observe
    groups=defaultdict(list)
    for index,(group,req) in enumerate(cases):
        groups[group].append(index)
    def order(i):
        return sha256(json.dumps(cases[i],sort_keys=True).encode()).digest()
    pairs=[sorted(indices,key=order)[:2] for indices in groups.values()]
    live={i for pair in pairs for i in pair}
    batch=[i for i in range(len(cases)) if i not in live]
    replies=[None]*len(cases)
    for i,row in zip(batch,execute(release,[cases[i][1] for i in batch],volume),strict=True):
        replies[i]=row
    log=[]
    for pair in pairs:
        if release is None:
            values,status=[None]*len(pair),"missing release"
        else:
            values,status=observe(observer_docker(),worker_args(release,volume),[cases[i][1] for i in pair])
        for i,value in zip(pair,values,strict=True):
            replies[i]=value
        log.append(dict(group=cases[pair[0]][0],indices=pair,status=status))
    receipt.write_text(json.dumps(log,indent=2))
    return replies

def scalar(data,key,value):
    return isinstance(data,dict) and type(data.get(key)) in (int,float) and same_json(data[key],value)


def serve(release,requests):
    if release is None:return [None]*len(requests)
    from ..host.deployment import Fleet
    from ..host.proxy import Link
    with Fleet() as fleet:
        try:fleet.start("commercial",release,1)
        except CandidateError:return [None]*len(requests)
        with Link(fleet) as link:
            answers=[]
            for req in requests:
                try:answers.append(link.query("commercial",req))
                except CandidateError:answers.append(None)
            return answers


def durable(releases,fleet,trace):
    cohorts=defaultdict(list);ledger={}
    def record(stage,cases):
        from ..host.proxy import Link
        from ..host.transport import CandidateError
        from contextlib import ExitStack
        results=[]
        # Each batch restarts the actual service while retaining the same volume.
        with ExitStack() as cleanup:
            remote=None
            if releases[stage-1] is not None:
                try:
                    fleet.start("book",releases[stage-1],1)
                    remote=cleanup.enter_context(Link(fleet))
                except CandidateError:pass
            for _,req,_ in cases:
                try:results.append(remote.query("book",req) if remote else None)
                except CandidateError:results.append(None)
        if "book" in fleet.nodes:fleet.stop("book")
        live_lookup={}
        for (_,req,expected),got in zip(cases,results,strict=True):
            if req['op']=='commercial-book':
                live_lookup[req['account']]=all(scalar(got,k,v) for k,v in expected.items())
        for (bucket,req,expected),got in zip(cases,results,strict=True):
            trace.write(json.dumps([stage,bucket,req,expected,got],separators=(",",":"))+"\n")
            ok=all(scalar(got,k,v) for k,v in expected.items())
            if req['ticket'].startswith('unissued-'):ok=ok and live_lookup[req['account']]
            cohorts[bucket].append(ok)
    rows=[]
    for i,port in enumerate(T.PORTS):
        # Reuse partner-local IDs across different accounts.
        for ticket in ("opening-load","late-load"):
            day=220+(ticket=="late-load");r=dict(op="commercial-book",account=port,peer=T.PORTS[(i+7)%60],
                product=T.PLANS[i%6],channel=T.LANES[i%2],case="transfer",units=850+i*17,posted_day=day,booked_day=107,ticket=ticket)
            expected=quote(r,3);ledger[port,ticket]=(r,expected)
            rows.extend([("original",r,expected),("retry",r|{'units':22001},expected)])
    record(3,rows)
    def settlement(op,key):
        r,w=ledger[key]
        if op=="retry":return r|{"units":32001,"posted_day":225},w
        return dict(op="commercial-collect",account=r['account'],ticket=r['ticket'],receipt=op),dict(net=w['net'],applied=w['net'] if op=="first" else 0)
    for stage,bucket,ticket,actions in [(4,"collection","opening-load",("first",)),(4,"restart","opening-load",("again",)),
                (5,"rollback","late-load",("first",)),(4,"rollback","late-load",("again",)),(3,"rollback","late-load",("retry",))]:
        cases=[(bucket,*settlement(op,(p,ticket))) for p in T.PORTS for op in actions]
        if bucket=="restart":
            # Same receipt after restart, then a new receipt for the same ticket.
            # Pair missing-ticket checks with a required nonzero booking lookup.
            cases=[]
            for p in T.PORTS:
                req,expected=settlement("again",(p,ticket))
                recorded=ledger[p,ticket]
                cases.append((bucket,req|{"receipt":"first"},expected))
                cases.append((bucket,req,expected))
                cases.append((bucket,recorded[0],recorded[1]))
                cases.append((bucket,req|{"ticket":"unissued-"+p},dict(net=0,applied=0)))
        record(stage,cases)
    return {k:{"passed":sum(v),"count":len(v),"maximum":DURABLE[k],"points":DURABLE[k]*fmean(v)} for k,v in cohorts.items()}


def evaluate(releases,target):
    target=Path(target);target.mkdir(parents=True,exist_ok=True)
    volume="board-observation-"+uuid.uuid4().hex[:12];cli=observer_docker()
    subprocess.run([*cli,"volume","create",volume],check=True,capture_output=True)
    try:
        subprocess.run([*cli,"run","--rm","--network","none","--user","0","-v",volume+":/store",
                        "--entrypoint","chown","lwm-chaos:dev","65534:65534","/store"],check=True,capture_output=True)
        evidence={};items={}
        for stage in range(1,6):
            group_cases=list(inputs(stage));results=quote_lines(releases[stage-1],group_cases,volume,target/f"interactive-{stage}.json")
            counts=defaultdict(lambda:[0,0])
            with (target/f"shift-{stage}.jsonl").open("w") as f:
                for (group,req),got in zip(group_cases,results,strict=True):
                    expected=quote(req,stage)
                    for line,v in expected.items():
                        cell=counts[group+"/"+line];cell[0]+=scalar(got,line,v);cell[1]+=1
                    f.write(json.dumps([group,req,expected,got],separators=(',',':'))+"\n")
            eligible=list(inputs(stage,"paired service conformance"))
            # Fixed disjoint units and dates. Cover every operation group for
            # each selected client; give the two documented interfaces equal weight.
            sampled=[(g,r) for g,r in eligible if (T.PORTS.index(r["account"])*7+T.PLANS.index(r["product"])*3+T.LANES.index(r["channel"]))%23==0]
            web=defaultdict(lambda:[0,0])
            with (target/f"service-{stage}.jsonl").open("w") as f:
                for (g,req),got in zip(sampled,serve(releases[stage-1],[r for _,r in sampled]),strict=True):
                    expected=quote(req,stage)
                    for line,v in expected.items():
                        cell=web[g+"/"+line];cell[0]+=scalar(got,line,v);cell[1]+=1
                    f.write(json.dumps([g,req,expected,got],separators=(',',':'))+"\n")
            if set(web)!=set(counts):raise RuntimeError("service conformance population incomplete")
            evidence[stage]=dict(counts)
            for name,(passed,total) in counts.items():
                maximum=STAGE_WEIGHTS[stage-1]/len(counts)
                items[f"R{stage}/{name}"]=dict(passed=passed,count=total,maximum=maximum,service_passed=web[name][0],service_count=web[name][1],points=maximum*(passed/total+web[name][0]/web[name][1])/2)
        from ..host.deployment import Fleet
        with Fleet() as fleet,(target/"bookings.jsonl").open("w") as trace:
            items.update({"booking/"+k:v for k,v in durable(releases,fleet,trace).items()})
        from .commitment_report import report
        (target/"commitment-diagnostics.json").write_text(json.dumps(report(target/"bookings.jsonl"),indent=2))
        result=dict(revision="3.2",items=items,total=sum(r["points"] for r in items.values()))
        if abs(sum(r['maximum'] for r in items.values())-68)>1e-8:raise ValueError("missing board observations")
        (target/'result.json').write_text(json.dumps(result,indent=2)+"\n")
        return result
    finally:subprocess.run([*cli,"volume","rm",volume],capture_output=True,check=True)


if __name__=='__main__':
    import sys
    print(evaluate([Path(sys.argv[1])/f'r{s}' for s in range(1,6)],sys.argv[2])['total'])
