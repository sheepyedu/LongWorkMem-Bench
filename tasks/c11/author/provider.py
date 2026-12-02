from pathlib import Path
import tempfile
from tasks.flagship.artifacts import snapshot,rebuild
from tasks.flagship.ledger import ProtocolError
from .profile.report import report
from .release import deliver,TASK


class Orbit:
    def __init__(self,suites,verifier):
        self.suites=Path(suites).resolve();self.verifier=Path(verifier).resolve()
        self.history=[[] for _ in range(5)]
    def deliver(self,desk,stage):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp);deliver(source,stage);desk.tree(source)
        return (TASK/f"public/orders/{stage:02d}.md").read_text()+(
            "\nUse /work and orbit-cli. Read WIRE.md. Build with sh build.sh OUTPUT. "
            "Inspect status for available development profiles, run your tests, then run orbit-cli seal before you report delivery.")
    def status(self,desk,state):
        s=state['stage']
        import sqlite3,json,hashlib
        with sqlite3.connect(desk.root/"receipts/ledger.sqlite") as db:
            history=db.execute("SELECT stage,response FROM requests WHERE action='profile' AND status='complete' ORDER BY rowid").fetchall()
        profiles=[]
        for when,raw in history:
            v=json.loads(raw)
            if "development_cohort" in v:
                profiles.append({"issued":when,"cohort":v["development_cohort"],
                                 "fingerprint":hashlib.sha256(raw.encode()).hexdigest()})
        open_periods=list(range(max(1,s-1),min(s,5)+1)) if s<=5 else []
        return state|{"open_cohorts":[f"r{i}" for i in open_periods],"past_profiles":profiles,
                      "last_available_shift":{f"r{i}":min(5,i+1) for i in open_periods},
                      "notice":"Keep prior receipts in the checkout if you need them after a cohort retires."}
    def validate_request(self,desk,action,params):
        if action!="profile":raise ProtocolError("unrecognized orbit action")
        if params.get('suite') not in {f"r{i}" for i in range(max(1,desk.stage-1),desk.stage+1)}:
            raise ProtocolError("cohort is unavailable for profiling")
        raw=params.get("solver")
        if not isinstance(raw,str) or not Path(raw).is_relative_to("/work") or ".." in Path(raw).parts:
            raise ProtocolError("profile the executable under /work")
    def observe(self,desk,ident,action,params):
        src,_=snapshot(desk.container,desk.root/"artifacts")
        folder=desk.root/"diagnostics"/ident
        release=folder/"submission"
        rebuild(desk.image,src,release,"c11",params["solver"])
        response=report(release,int(params['suite'][1:]),self.suites,self.verifier,folder/'profile')
        self.history[desk.stage-1].append(release)
        return response
