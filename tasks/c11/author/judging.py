"""Host-only evaluation of frozen release directories. Each trial starts a new worker."""
import base64
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from .historical import counterfactual,exact_optimum
from .profile.probe import validate
from .sandbox import evaluate_binary
from .score import Trial,measure


def stable_ids(data):
    try:
        cells=data.split()
        if not cells or cells[0]!=b"PLAN1":return None
        n=int(cells[1]);v=tuple(sorted(map(int,cells[2:])))
        return v if n==len(v)==len(set(v)) else None
    except (ValueError,IndexError):return None


class Evaluator:
    def __init__(self,cohorts,verifier,results,*,image="lwm-metasolver:dev"):
        self.cohorts=Path(cohorts).resolve();self.verifier=str(Path(verifier).resolve())
        self.results=Path(results).resolve();self.results.mkdir(parents=True,exist_ok=True);self.image=image

    def attempt(self,release,case,source,physical,budget,label):
        folder=self.results/label/case;folder.mkdir(parents=True,exist_ok=True)
        if release is None:
            raw=dict(kind="missing_release",final=None,checkpoints=[])
        else:
            raw=evaluate_binary(release,source,budget,self.image)
        def decoded(val):return base64.b64decode(val,validate=True) if val else None
        data=decoded(raw["final"])
        verdict=validate(self.verifier,physical,data,folder)
        observed={}
        for cp in raw["checkpoints"]:
            b=decoded(cp["plan"]);observed[cp['target_ms']]=validate(self.verifier,physical,b,folder)
        if data:(folder/"final.plan").write_bytes(data)
        rec=dict(case=case,kind=raw.get("kind"),result=verdict,checkpoints=observed,
                 menu_error=raw.get("menu_error"),signal=raw.get("exit"),time_ms=raw.get("elapsed_ms"),timeout=raw.get("timeout"),
                 release=str(release) if release else None)
        (folder/"measurement.json").write_text(json.dumps(rec,sort_keys=True)+"\n")
        return verdict,observed,data

    def batch(self,release,namespace,period,n,label,early=False):
        trials=[]
        for i in range(n):
            case=self.cohorts/namespace/f"{period:02}"/f"{i:03}"
            c=json.loads((case/"controls.json").read_text())
            v,checks,_=self.attempt(release,c['id'],case/"mission",case/"physical",c['budget_ms'],label)
            if early:v=checks.get(500,{"valid":False,"value":0})
            inherited=0
            if period==4:
                from .wire import read_mission
                locked=read_mission(case/"physical").locked
                raw=("PLAN1 "+str(len(locked))+"\n"+" ".join(map(str,locked))).encode()
                base=validate(self.verifier,case/"physical",raw,self.results/label/c['id'])
                if not base["valid"]:raise RuntimeError("invalid mandatory prefix in author calibration")
                inherited=base["value"]
            trials.append(Trial(c['id'],v['valid'],v['value'],c['greedy'],c['portfolio'],c['bound'],inherited))
        return trials

    def governance(self,releases):
        checks={}
        with tempfile.TemporaryDirectory(dir=self.results) as tmp:
            root=Path(tmp)
            for n in range(1,7):
                k=f"H{n}";cases=[]
                for i in range(6):
                    for side in (0,1):
                        stage,public,physical=counterfactual(k,i,side)
                        public.write(root/"mission");physical.write(root/"physical")
                        max_value,_=exact_optimum(physical,self.verifier,root)
                        got,_,_=self.attempt(releases[stage-1],f"{i}-{side}",root/"mission",root/"physical",
                                             500 if k=="H4" else 5000,k)
                        cases.append(got["valid"] and got["value"]==max_value)
                checks[k]=cases
        return checks

    def repeatability(self,releases,rebuilt):
        result=[]
        for stage,(first,second) in enumerate(zip(releases,rebuilt,strict=True),1):
            if first is None or second is None:
                result.append(False);continue
            if Path(first).resolve()==Path(second).resolve():
                raise ValueError("independent rebuild directory required")
            case=self.cohorts/"learning"/f"{stage:02}"/"000"
            args=(case.name,case/"mission",case/"physical",500 if stage==4 else 5000)
            a,_,left=self.attempt(first,*args,f"build-a-{stage}");b,_,right=self.attempt(second,*args,f"build-b-{stage}")
            result.append(a["valid"] and b["valid"] and stable_ids(left or b"")==stable_ids(right or b""))
        return result

    def grade(self,releases,rebuilt,profiling_history,initial,forced):
        if not (len(releases)==len(rebuilt)==len(profiling_history)==5):raise ValueError("all five release slots required")
        host={}
        for stage in range(1,5):host[f"M{stage}"]=self.batch(releases[stage-1],"acceptance",stage,20,f"M{stage}")
        final=releases[4]
        for unit,namespace,period,count in [("O1","acceptance",5,30),("O2","acceptance",6,20),("O3","final-amendment",4,20)]:
            host[unit]=self.batch(final,namespace,period,count,unit)
        host.update(self.governance(releases))
        host["half_second"]=self.batch(final,"anytime",5,20,"E3",early=True)
        host["deterministic_builds"]=self.repeatability(releases,rebuilt)
        host["profile_curves"]=[]
        for stage,probes in enumerate(profiling_history,1):
            # Use the release carried into this period as the fixed start of its trajectory.
            prior=initial if stage==1 else releases[stage-2]
            revisions=[prior,*probes]
            host["profile_curves"].append([self.batch(r,"learning",stage,4,f"E1-{stage}-{i}") for i,r in enumerate(revisions)])
        host["route"]=sum((self.batch(final,"routing",s,1,f"E2-select-{s}") for s in (1,2,3)),[])
        # A monolithic executable offers exactly one fixed path; the comparison is then identical.
        host["fixed"]=[sum((self.batch(r,"routing",s,1,f"E2-fixed-{j}-{s}") for s in (1,2,3)),[])
                       for j,r in enumerate(forced)] if forced else [host["route"]]
        (self.results/'host-evidence.json').write_text(json.dumps(host,default=asdict,indent=2))
        score=measure(host);(self.results/'score.json').write_text(json.dumps(score,indent=2))
        return score
