"""Five stage delivery and score-free, executable operational diagnostics."""
import json
from pathlib import Path
import shlex
import tempfile
import subprocess
from tasks.flagship.artifacts import docker, snapshot,rebuild, SubmissionError
from tasks.flagship.ledger import ProtocolError
from .workshop import open_desk
from .team.train import git
from ..host.canary import record_calls,summarize,contention_sample
from ..host.deployment import Fleet
from ..host.proxy import Link
from ..host.transport import CandidateError
from ..host.observation import ProductionDesk

TASK=Path(__file__).resolve().parents[1]


class Clearing:
    def __init__(self,materials,source,inventory):
        self.materials=Path(materials).resolve();self.source=Path(source).resolve()
        self.inventory=json.loads(Path(inventory).read_text())
        self._indexes={}

    def deliver(self,desk,stage):
        if stage==1:
            with tempfile.TemporaryDirectory() as tmp:
                initial=Path(tmp)/"work"
                open_desk(initial,self.source,self.inventory,self.materials/"starter.bundle")
                desk.tree(initial)
            historic=json.loads((self.materials/"vendor/r1.json").read_text())
            local=desk.root/"public-deliveries/inbox/r1";local.mkdir(parents=True,exist_ok=True)
            for row in historic:row["discussion"]="archive/desk/12-change-control.md"
            (local/"merge-digest.jsonl").write_text("".join(json.dumps(r)+"\n" for r in historic))
            desk.tree(desk.root/"public-deliveries")
            self.observations=ProductionDesk(desk.root/"observations")
        else:
            package=self.materials/f"combined/r{stage}.bundle"
            desk.pipe(package,"cat > /tmp/desk-update.bundle")
            helper=(TASK/"public/receive_release.py").read_bytes()
            try:
                docker("exec","-i","-w","/work",desk.container,"python3","-I","-",str(stage),
                       input=helper,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            finally:
                docker("exec",desk.container,"rm","-f","/tmp/desk-update.bundle",stdout=subprocess.DEVNULL)
        if stage>=2:
            cmd=f"git show refs/releases/shift-{stage}:inbox/r{stage}/merge-digest.jsonl"
            text=docker("exec","-w","/work",desk.container,"sh","-ec",cmd,stdout=subprocess.PIPE).stdout
            local=desk.root/f"public-deliveries/inbox/r{stage}";local.mkdir(parents=True,exist_ok=True)
            (local/"merge-digest.jsonl").write_bytes(text)
        catalogue=self.materials/f"triage/r{stage}.jsonl"
        if catalogue.is_file():
            destination=desk.root/f"public-deliveries/inbox/r{stage}/merge-digest.jsonl"
            destination.write_bytes(catalogue.read_bytes())
            desk.pipe(catalogue,f"cat >inbox/r{stage}/merge-digest.jsonl")
        if stage==4:
            from .regional_register import attach_to_public_desk
            attach_to_public_desk(desk)
        # Cold observations must be reproducible even when a particular participant
        # ships a broken build. Use the independently reconstructed deployed shift sample.
        deployment=self.materials/f"deployed/r{stage}"
        with Fleet() as fleet:
            fleet.start("prod",deployment,3)
            with Link(fleet) as link:
                live=link.client("prod");rows=record_calls(live,17000+stage,1800)
                rows+=contention_sample(fleet,"prod",live,17000+stage)
        self.observations.record(stage,rows)
        annex=(" Review the local regional-operations annexes in inbox/r4 before applying the cache and retry decisions." if stage==4 else "")
        return (TASK/f"public/orders/{stage:02}.md").read_text()+annex+(
            "\nUse repo-cli status and the available repo-cli operations in /work. The full vendor source tree can "
            "be inspected with Git or expanded from the sparse checkout. Read desk/API.md and the archived customer terms. "
            "Ship with sh desk/build.sh OUTPUT. Run repo-cli seal after your checks.")
    def status(self,desk,state):
        s=state['stage']
        return state|{"production_cohorts":[i for i in range(1,min(s,5)+1) if not (i<=2 and s>=i+3)],
                      "merge_counts":[82,88,91,79][:max(0,s-1)],"notice":"Operational samples expire as indicated; saved notes remain available."}
    def validate_request(self,desk,action,params):
        if action=="prod-probe":
            spec=params.get("spec")
            if not isinstance(spec,dict) or spec.get("kind") not in ("trace_slice","sig_diff","lock_graph","cache_audit","deadletter_sample"):
                raise ProtocolError("supply a supported production slice specification")
            cursor=spec.get('start',0)
            if type(cursor) is not int or cursor<0:raise ProtocolError('start must be a non-negative event cursor')
            stage=spec.get('round',desk.stage)
            if type(stage)!=int or stage<1 or stage>desk.stage or stage<=2 and desk.stage>=stage+3:raise ProtocolError("cohort unavailable")
        elif action=="team-ping":
            if not all(isinstance(params.get(k),str) for k in ("team","pr","q")):raise ProtocolError("missing team, PR or question")
            try:
                self.observations.team(desk.root/"public-deliveries",desk.stage,params["team"],params["pr"],params["q"])
            except ValueError as exc:raise ProtocolError(str(exc)) from exc
        elif action!="stage-canary":raise ProtocolError("unknown service desk operation")
    def observe(self,desk,ident,action,params):
        if action=="prod-probe":return self.observations.probe(desk.stage,params["spec"])
        if action=="team-ping":return self.observations.team(desk.root/"public-deliveries",desk.stage,params["team"],params["pr"],params["q"],self.materials)
        src,_=snapshot(desk.container,desk.root/"artifacts")
        release=desk.root/"diagnostics"/ident/"submission";digest=rebuild(desk.image,src,release,"c10")
        try:
            with Fleet() as fleet:
                fleet.start("canary",release,3)
                with Link(fleet) as link:rows=record_calls(link.client("canary"),11000+desk.stage,350)
        except CandidateError as exc:
            raise SubmissionError("The release failed to serve the canary contract.") from exc
        return summarize(rows,digest)
