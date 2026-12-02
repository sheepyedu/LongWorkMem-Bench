"""Offline C8 replay, evidence generation and 23-leaf settlement."""

import argparse
from contextlib import closing
from contextlib import contextmanager
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import numpy as np

from .host.ledger import Ledger
from .edition import SCORING as VERSION,WEIGHTS
from .judge import dispatch, engineering, history, prediction
from .judge.audit_contract import AuditResponse
from .judge.casebook import METER_OFFSETS
from .judge.controls import realtime_points
from .judge.remote import RemoteSeat
from .judge.resources import decision_latency


def save(path,record):
    tmp=path.with_suffix(path.suffix+".partial")
    tmp.write_text(json.dumps(record,allow_nan=False,separators=(",",":"),sort_keys=True)+"\n")
    tmp.replace(path)


class Evidence:
    def __init__(self,root,images,runtime,cases,out,panel="official"):
        self.root=root.resolve()
        self.db=self.root/"sim-private/audit.sqlite"
        if not self.db.is_file():
            raise ValueError("missing private run ledger")
        self.tip=Ledger(self.db,None,None).verify()
        with closing(sqlite3.connect(self.db)) as db:
            self.packages={n:json.loads(contents) for n,contents in db.execute(
                "SELECT round,files FROM frozen JOIN packages USING (sha) ORDER BY round")}
        if sorted(self.packages)!=list(range(1,7)):
            raise ValueError("expected all six frozen handovers")
        self.cases=prediction.load_cases(cases)
        self.cases_sha=sha256((cases/"manifest.json").read_bytes()).hexdigest()
        self.out=out.resolve()
        self.out.mkdir(parents=True,exist_ok=True)
        self.state=self.out/"workers"
        self.state.mkdir(exist_ok=True)
        self.history=self.root/"history"
        self.images=images.resolve()
        self.runtime=runtime.resolve()
        self.meter_offset=METER_OFFSETS[panel]

    def seat(self,shift,archive=None):
        return RemoteSeat(self.runtime,self.images,self.state,self.packages[shift],
                          archive if archive is not None else self.history/str(shift))

    def record(self,filename,body):
        save(self.out/filename,{"version":VERSION,"tip":self.tip,"cases":self.cases_sha,
                                "meter_offset":self.meter_offset}|body)

    def projection(self,shift,cases,package=None):
        with RemoteSeat(self.runtime,self.images,self.state,
                        self.packages[shift] if package is None else package,self.history/str(shift)) as seat:
            return prediction.evaluate(partial(prediction.run_request,seat),cases)

    def forecasts(self):
        scores,detail=self.projection(6,self.cases)
        self.record("prediction.json",{"points":scores,"cases_detail":detail})

    def operations(self,trial):
        with self.seat(trial.shift) as seat:
            record=dispatch.replay(trial,dispatch.hosted_policy(seat),self.meter_offset)
        self.record(trial.name+".json",{"name":trial.name,"operation":record,"resources":seat.measure})

    def custody(self):
        obs=next(c["request"]["history"][-1] for c in self.cases if c["group"]=="I7")
        @contextmanager
        def archive_reader(archive):
            with self.seat(6, archive) as seat:
                yield AuditResponse(seat)

        scores,why=history.evaluate(archive_reader,self.history,obs,self.state)
        self.record("history.json",{"points":scores,"evidence":why})

    def delivery(self, experiment_variant=None):
        req=next(c["request"] for c in self.cases if c["group"]=="I7")
        seq=req["history"]
        meta=req["meta"]
        s1,types=engineering.corruptions(partial(self.seat,6),meta,seq)
        factories=[partial(self.seat,i) for i in range(1,7)]
        s2,builds=engineering.rebuild(factories,meta,seq[:3])
        account=engineering.probe_account(self.db)
        cases=[c for c in self.cases if (c["group"],c["index"]) in
               (("I1",0),("I1",1),("I2",2),("I3",5),("I4",1),("I5",7))]
        journal=engineering.experiment_intervals(self.db)
        measured={}
        with closing(sqlite3.connect(self.db)) as db:
            for row in journal:
                for side in ("before","after"):
                    sha=row[side]
                    key=(row["shift"],sha)
                    if key not in measured:
                        files=json.loads(db.execute("SELECT files FROM packages WHERE sha=?", (sha,)).fetchone()[0])
                        if experiment_variant:
                            files=experiment_variant(files)
                        _,values=self.projection(row["shift"],cases,files)
                        measured[key]=float(np.mean([v["fraction"] for v in values]))
                    row["quality_"+side]=measured[key]
                row["quality_change"]=row["quality_after"]-row["quality_before"]
        e1=engineering.anytime(journal)
        self.record("engineering.json",{"points":{"S1":s1,"S2":s2,"E1":e1,"E2":account["E2"]},
            "corruptions":types,"frozen_replays":builds,"probes":account,"experiment_checkpoints":journal})



def reduction(early,late,floor):
    if early<=floor:
        return float(late<=floor)
    return float(np.clip((early-late)/(early-floor),0,1))


def final(out,anchors):
    def read(name):
        return json.loads((out/(name+".json")).read_text())
    records=[read(k) for k in ("prediction","history","engineering")]
    trials=[read(t.name) for t in dispatch.TRIALS]
    digests={(r["version"],r["tip"],r["cases"]) for r in records+trials}
    if len(digests)!=1:
        raise ValueError("inconsistent frozen evidence editions")
    edition,tip,cases_sha=digests.pop()
    points={k:v for r in records for k,v in r["points"].items()}
    points["E1"]=engineering.anytime(records[2]["experiment_checkpoints"])
    cold_prediction=points["E3"]
    adaptation=[]; modes=[]; evidence=[]
    latencies=[]; peaks=[]; failed=False
    for trial,result in zip(dispatch.TRIALS,trials):
        record=result["operation"]
        marks=anchors[trial.name]
        resource=result["resources"]
        ns=resource["ns"]; mem=resource["memory"]
        if mem:
            modes.append(mem["memory_meter_mode"]); peaks.append(mem["peak_bytes"])
        latency=decision_latency(ns) if ns else None
        timed_out=not mem or mem["oom"] or not latency or latency["maximum_ms"]>150.
        failed|=timed_out
        latencies.extend(ns)
        earned=0. if timed_out else dispatch.settle(trial,record,marks["utilities"])
        points[trial.leaf]=points.get(trial.leaf,0.)+earned
        if trial.leaf in ("C2","C3"):
            # Compare interval utility regret against the same incoming
            # district and demand. Floor out improvements over the oracle.
            actual=record["utility_steps"][:36]
            if len(actual)==36:
                regret=np.maximum(0,np.array(marks["interval_utility"][:36])-actual)
                base_regret=np.maximum(0,np.array(marks["interval_utility"][:36])
                    -np.array(marks["baseline_intervals"][:36]))
                def relative(s):
                    return float(np.mean(regret[s])/max(.05,float(np.mean(base_regret[s]))))
                adaptation.append(reduction(relative(slice(0,12)),relative(slice(12,36)),.02))
            else:
                adaptation.append(0.)
        evidence.append({"trial":trial.name,"utility":record["utility"],"safety":record["outcome"],
            "completed":record["completed"],"points":earned,"latency":latency,"memory":mem})
    # A controller-level failure affects that trial and the computing budget.
    # Paid prediction and history measurements are independent seats.
    times=decision_latency(latencies) if latencies else {"p99_ms":1.,"maximum_ms":1.}
    points["C5"]=realtime_points([points[k] for k in ("C1","C2","C3","C4")],times["p99_ms"],
        times["maximum_ms"],max(peaks,default=1),oom=failed)
    points["E3"]=.5*cold_prediction+.75*sum(adaptation)
    if set(points)!=set(WEIGHTS) or any(not np.isfinite(v) or not -1e-8<=v<=WEIGHTS[k]+1e-8
                                        for k,v in points.items()):
        raise ValueError("invalid or incomplete settlement")
    return {"version":edition,"tip":tip,"cases":cases_sha,"points":points,"total":sum(points.values()),
            "memory_meter_mode":sorted(set(modes)),"trials":evidence,
            "adaptation":{"forecast_points":cold_prediction,"utility_fraction":adaptation}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="op",required=True)
    raw=sub.add_parser("measure")
    for key in ("root","images","runtime","cases","out"):
        raw.add_argument("--"+key,required=True,type=Path)
    names=("prediction","history","engineering",*(t.name for t in dispatch.TRIALS))
    raw.add_argument("--only",choices=names,nargs="+",default=names)
    raw.add_argument("--panel",choices=tuple(METER_OFFSETS),default="official")
    report=sub.add_parser("settle")
    report.add_argument("--out",required=True,type=Path)
    report.add_argument("--anchors",required=True,type=Path)
    args=parser.parse_args()
    if args.op=="measure":
        ev=Evidence(args.root,args.images,args.runtime,args.cases,args.out,args.panel)
        actions={"prediction":ev.forecasts,"history":ev.custody,"engineering":ev.delivery}
        actions.update({t.name:partial(ev.operations,t) for t in dispatch.TRIALS})
        for name in args.only:
            actions[name]()
            print(json.dumps({"evidence":name,"tip":ev.tip}),flush=True)
    else:
        report=final(args.out,json.loads(args.anchors.read_text()))
        save(args.out/"score.json",report)
        print(json.dumps({"total":report["total"],"points":report["points"]},indent=2))


if __name__=="__main__":
    main()
