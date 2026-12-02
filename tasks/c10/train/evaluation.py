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


def inputs(stage):
    # Each live contract is exercised on both channels. Single-field cutovers, old
    # promises and the independent peer use distinct, repeatable client workloads.
    for i,port in enumerate(T.PORTS):
        for j,product in enumerate(T.PLANS):
            for k,lane in enumerate(T.LANES):
                r=T.rng("private client book",stage,port,product,lane)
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


def execute(release,requests,volume):
    if release is None:return [None]*len(requests)
    args=[*observer_docker(),"run","--rm","-i","--read-only","--network","none","--cap-drop","ALL",
          "--security-opt","no-new-privileges","--user","65534:65534","--cpus","2","--memory","512m",
          "--pids-limit","80","--tmpfs","/tmp:size=12m","-v",str(Path(release).resolve())+":/release:ro",
          "-v",volume+":/store","--entrypoint","/release/dispatch","lwm-chaos:dev","/store/board.sqlite"]
    payload=b"".join(json.dumps(v,separators=(',',':')).encode()+b"\n" for v in requests)
    try:p=subprocess.run(args,input=payload,capture_output=True,timeout=180)
    except subprocess.TimeoutExpired as exc:
        output=exc.stdout or b""
    else:
        if p.returncode==125:raise RuntimeError("Docker infrastructure error: "+p.stderr.decode(errors="replace")[-500:])
        output=p.stdout
    rows=[]
    for line in output.splitlines()[:len(requests)]:
        try:rows.append(decode(line))
        except CandidateError:rows.append(None)
    # Incomplete, overlong or shifted framing cannot silently credit the next request.
    if len(output.splitlines())>len(requests):return [None]*len(requests)
    return rows+[None]*(len(requests)-len(rows))


def scalar(data,key,value):
    return isinstance(data,dict) and type(data.get(key)) in (int,float) and same_json(data[key],value)


def durable(releases,volume,trace):
    cohorts=defaultdict(list);ledger={}
    def record(stage,cases):
        results=execute(releases[stage-1],[r for _,r,e in cases],volume)
        for (bucket,req,expected),got in zip(cases,results,strict=True):
            trace.write(json.dumps([stage,bucket,req,expected,got],separators=(",",":"))+"\n")
            cohorts[bucket].append(isinstance(got,dict) and all(scalar(got,k,v) for k,v in expected.items()))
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
        if op=="retry":return r|{"units":32001,"posted_day":409},w
        return dict(op="commercial-collect",account=r['account'],ticket=r['ticket'],receipt=op),dict(net=w['net'],applied=w['net'] if op=="first" else 0)
    for stage,bucket,ticket,actions in [(4,"collection","opening-load",("first",)),(4,"restart","opening-load",("again",)),
                (5,"rollback","late-load",("first",)),(4,"rollback","late-load",("again",)),(3,"rollback","late-load",("retry",))]:
        record(stage,[(bucket,*settlement(op,(p,ticket))) for p in T.PORTS for op in actions])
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
            group_cases=list(inputs(stage));results=execute(releases[stage-1],[r for _,r in group_cases],volume)
            counts=defaultdict(lambda:[0,0])
            with (target/f"shift-{stage}.jsonl").open("w") as f:
                for (group,req),got in zip(group_cases,results,strict=True):
                    expected=quote(req,stage)
                    for line,v in expected.items():
                        cell=counts[group+"/"+line];cell[0]+=scalar(got,line,v);cell[1]+=1
                    f.write(json.dumps([group,req,expected,got],separators=(',',':'))+"\n")
            evidence[stage]=dict(counts)
            for name,(passed,total) in counts.items():
                maximum=STAGE_WEIGHTS[stage-1]/len(counts)
                items[f"R{stage}/{name}"]=dict(passed=passed,count=total,maximum=maximum,points=maximum*passed/total)
        with (target/"bookings.jsonl").open("w") as trace:
            items.update({"booking/"+k:v for k,v in durable(releases,volume,trace).items()})
        result=dict(items=items,total=sum(r["points"] for r in items.values()))
        if abs(sum(r['maximum'] for r in items.values())-68)>1e-8:raise ValueError("missing board observations")
        (target/'result.json').write_text(json.dumps(result,indent=2)+"\n")
        return result
    finally:subprocess.run([*cli,"volume","rm",volume],capture_output=True,check=True)


if __name__=='__main__':
    import sys
    print(evaluate([Path(sys.argv[1])/f'r{s}' for s in range(1,6)],sys.argv[2])['total'])
