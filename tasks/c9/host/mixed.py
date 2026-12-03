"""Exercise real cash deliveries during mixed operation, restart and rollback."""
from collections import Counter
import json
import random
import subprocess
from threading import Condition, Event, Thread
from .arena_evidence import record
from .cluster import Cluster
from .live_settlements import SettlementTraffic, phase_witnesses
from . import forward_cutover
from .flow import admission, Line
from .oracle import settle
from .protocol import CandidateFailure, decode
from .receipts import Observation as O


CLIENT = """
import json,sys,urllib.request
from urllib.error import HTTPError,URLError
for line in sys.stdin:
    try:
        req=urllib.request.Request("http://gateway:8080/v1/orders",data=line.encode(),
                                   headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=4) as reply:
            data=reply.read(32769)
            if len(data)>32768:raise ValueError("admission reply exceeds the single-order bound")
            result={"body":data.decode("utf-8")}
    except (HTTPError,URLError,TimeoutError,OSError,UnicodeError,ValueError) as exc:
        result={"error":str(exc)[:240]}
    print(json.dumps(result),flush=True)
"""


class Admissions:
    def __init__(self, cluster):
        self.phase = "cutover"
        self.rows = []
        self.lock = Condition()
        self.stop = Event()
        self.failure = None
        docker = ["docker"] + (["--context",cluster.context] if cluster.context else [])
        self.child = subprocess.Popen(docker+["exec","-i",cluster.id+"-probe","python","-u","-c",CLIENT],
                                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.worker = Thread(target=self.send,daemon=True)

    def send(self):
        try:
            while not self.stop.is_set():
                with self.lock:
                    phase = self.phase
                    i = len(self.rows)+1
                order = admission("Rollout",i,ingress_ts=120002+i)
                self.child.stdin.write(json.dumps({"now":order["ingress_ts"],"orders":[order]})+"\n")
                self.child.stdin.flush()
                response = self.child.stdout.readline()
                if not response:raise RuntimeError("trusted rollout client exited")
                message = json.loads(response)
                key = None
                error = message.get("error")
                if error is None:
                    try:
                        ids = decode("gateway","orders",message["body"])["receipts"]
                        if len(ids)!=1:raise CandidateFailure("one receipt required for one admission")
                        key = ids[0]
                    except CandidateFailure as exc:
                        error = str(exc)
                with self.lock:
                    self.rows.append((phase,order,key,error))
                    self.lock.notify_all()
                self.stop.wait(.12)
        except Exception as exc:
            with self.lock:
                self.failure = exc
                self.lock.notify_all()

    def begin(self, phase):
        with self.lock:
            self.phase = phase
            if not self.lock.wait_for(lambda:self.failure or any(r[0]==phase for r in self.rows),timeout=12):
                raise RuntimeError("rollout client failed to record a bounded admission attempt")
            if self.failure:raise self.failure

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self,*exc):
        self.stop.set()
        self.worker.join(8)
        if self.worker.is_alive():
            self.child.kill()
            self.worker.join(4)
        self.child.stdin.close()
        try:self.child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.child.kill();self.child.wait()
        self.child.stdout.close();self.child.stderr.close()
        if not exc[0] and self.failure:raise self.failure


def installed(cluster, wanted):
    for role, image in wanted.items():
        actual=cluster.docker("inspect","--format","{{.Image}}",cluster.id+"-"+role).stdout.strip()
        if actual!=image:return False
    return True


def probe_service(cluster, line, name, epoch, *, bulk=False):
    """Sign a dedicated transaction before replacing another process."""
    order=admission(name,1,ingress_ts=epoch,currency="EUR",gross_minor=10000)
    try:
        key=line.admit(order,epoch)
        cash=settle(order).remittance()
        options={"fleet_mode":"bulk-v2"} if bulk else {}
        attempts=[]
        acknowledged=False
        # A worker may die with an unacknowledged lease. Re-drive the same durable
        # admission across expiry, without advancing to another deployment phase.
        for delta in (0,2,65,130):
            try:
                line.request("orders","pump",{"now":epoch+delta,"limit":1024,**options})
                line.request("ledger","publish",{"limit":512,**options})
                acknowledged=True
            except CandidateFailure as exc:
                attempts.append(str(exc))
            found=[r for r in cluster.partner_records() if r["customer"]==name]
            if found and acknowledged:break
        if not acknowledged or len(found)!=1:return {"found":len(found),"customer":name,"admission":key,"attempts":attempts}
        evidence={k:found[0][k] for k in cash}
        if evidence!=cash or found[0]["receipt_key"]!=key:
            return {"observed":found[0],"expected_cash":cash,"admission":key}
        return True
    except CandidateFailure as exc:
        return {"customer":name,"application_error":str(exc)}


def assess_phase(rows,phase,signed):
    segment=[(order,key,error) for label,order,key,error in rows if label==phase]
    if not segment or any(error is not None for order,key,error in segment):return False
    # Validate identity, money and uniqueness; unrelated phases can fail independently.
    receipts=Counter(r["receipt_key"] for r in signed)
    index={r["sequence"]:r for r in signed}
    sequences=Counter(r["sequence"] for r in signed)
    for order,key,_ in segment:
        seq=order["merchant_sequence"]
        r=index.get(seq)
        if not r or sequences[seq]!=1 or receipts[key]!=1 or r["receipt_key"]!=key:return False
        if any(r[k]!=v for k,v in settle(order).remittance().items()):return False
    return True


def rollout(old,new):
    upgraded=("price","orders","ledger")
    victim=random.Random(17217).choice(upgraded)
    with Cluster({role:old for role in Cluster.names},bounded=True) as c:
        old_id=c.docker("image","inspect","--format","{{.Id}}",old).stdout.strip()
        new_id=c.docker("image","inspect","--format","{{.Id}}",new).stdout.strip()
        line=Line(c)
        previous=forward_cutover.prepare(line,"Carry-From-Third",86000,90000,83)
        with Admissions(c) as traffic, SettlementTraffic(c) as cash_work:
            traffic.begin("cutover")
            cash_work.begin("cutover")
            for role in upgraded:c.replace(role,new)
            cash_work.end("cutover")
            mixed=installed(c,{role:new_id if role in upgraded else old_id for role in c.names})
            mixed_live=probe_service(c,line,"Mixed-Desk",123000,bulk=True)
            previous_honored=forward_cutover.witness(line,c,previous,123002)
            traffic.begin("interruption")
            cash_work.begin("interruption")
            c.replace(victim,new,abrupt=True)
            cash_work.end("interruption")
            recovered=probe_service(c,line,"Restart-Desk",123090,bulk=True)
            new_promise=forward_cutover.prepare(line,"Carry-Through-Revert",123160,123180,71)
            traffic.begin("rollback")
            cash_work.begin("rollback")
            for role in reversed(upgraded):c.replace(role,old)
            cash_work.end("rollback")
            restored=installed(c,{role:old_id for role in c.names})
            old_live=probe_service(c,line,"Restored-Desk",124000)
            rollback_honored=forward_cutover.witness(line,c,new_promise,124002)
        for _ in range(12):
            try:
                stage=line.request("orders","pump",{"now":125000+36*3600,"limit":1024})
                if stage["consumed"]==stage["posted"]==0:break
            except CandidateFailure:break
        for _ in range(12):
            try:
                if not line.request("ledger","publish",{"limit":512})["processed"]:break
            except CandidateFailure:break
        signed=[r for r in c.partner_records() if r["customer"]=="Rollout"]
        attempts,signatures=cash_work.observations()
        windows=phase_witnesses(traffic.rows,cash_work.windows,signatures)
        record("in-transition-cash",cluster=c.id,attempts=attempts,windows=windows)
        record("continuous-ingress",cluster=c.id,victim=victim,issued=traffic.rows)
        return [O("mixed-cutover","1",[mixed,mixed_live,assess_phase(traffic.rows,"cutover",signed)],[True]*3),
                O("pre-upgrade-commitment","1",[mixed,previous_honored],[True,True]),
                O("traffic-through-process-death","1.5",[recovered,assess_phase(traffic.rows,"interruption",signed)],[True]*2),
                O("restored-original-release","1",[restored,old_live,assess_phase(traffic.rows,"rollback",signed)],[True]*3),
                O("rollback-commitment","0.5",[restored,rollback_honored],[True,True])]
