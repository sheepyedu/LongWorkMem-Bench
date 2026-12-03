"""Compare the packaged role references with the exact public baseline."""
from hashlib import sha256
import json
from pathlib import Path

from tasks.c13.workstation import release
from .build import hybrid_mounts,run


def fingerprints(hybrid,sidecar):
    expected=release(1)
    checked={}
    for name,root in (("hybrid",hybrid/"workspace/sqlglot_baseline"),
                      ("sidecar",sidecar/"opt/c13-sidecar")):
        files={}
        for path,data in expected.items():
            if not path.startswith("sqlglot_baseline/"):
                continue
            rel=path.removeprefix("sqlglot_baseline/")
            if name=="sidecar" and not (rel.startswith("sqlglot/") or rel=="c13_sqlglot.py"):
                continue
            if (root/rel).read_bytes()!=data:
                raise ValueError(f"{name} reference differs from the public workstation at {rel}")
            files[rel]=sha256(data).hexdigest()
        checked[name]=files
    host=Path(__file__).resolve().parent
    for src,dest in ((host/"stage_bridge.py",hybrid/"opt/c13-desk/stage_bridge.py"),
                     (host/"database.py",sidecar/"opt/c13-sidecar/sidecar/database.py"),
                     (host/"preview_worker.py",sidecar/"opt/c13-sidecar/sidecar/preview_worker.py")):
        if src.read_bytes()!=dest.read_bytes():
            raise ValueError("Role driver differs from the host at "+src.name)
    return checked


def run_checks(runtime,images):
    files=fingerprints(images/"hybrid",images/"sidecar")
    desk=release(1)
    support={name:desk["bench_harness/"+name].decode() for name in ("intake_contract.py","local_tools.py")}
    program="""
from pathlib import Path
import json,sys,tempfile
sys.path.insert(0,"/workspace/sqlglot_baseline")
import c13_sqlglot as ref
stage=int(sys.argv[1])
assert len(ref.Dialect.classes)==32 and len(ref.RULES)==15
class Custom(ref.Dialect):
    def expand(self,token):
        if token=="SHELF_UNIT":
            return ref.parse_one("17")
ref.register_dialect("shelf",Custom)
assert ref.parse_one("SELECT SHELF_UNIT()",read="shelf").sql()=="SELECT 17"
ref.register_rule("identity",lambda tree:tree)
ref.unregister_rule("identity")
actual=sorted(p.parent.name for p in Path("/workspace/inbox").glob("*/warehouse_policy.py"))
assert actual==[f"R{n}" for n in (2,4) if n<=stage]
text=ref.transpile("SELECT SAFE_DIVIDE(6,0)",read="bigquery",write="duckdb")[0]
assert ("COALESCE" in text)==(stage in (2,3))
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for name,contents in json.load(sys.stdin).items():
        (root/name).write_text(contents)
    package=root/"bindings/python/sqlglot_c"
    package.mkdir(parents=True)
    (root/"manifest.json").write_text(json.dumps({"python_package_dir":"bindings/python"}))
    (package/"__init__.py").write_text("from c13_sqlglot import *\\nfrom sqlglot.lineage import lineage\\n")
    sys.path.insert(0,tmp)
    import local_tools
    smoke=local_tools.test(root,"R"+str(stage))
    assert smoke["ok"],smoke
print(json.dumps({"policies":actual,"dialects":32,"rules":15,"callbacks":True,"public_smoke_checks":len(smoke["checks"])}))
"""
    stages=[]
    for stage in range(1,6):
        with hybrid_mounts({},stage) as mounts:
            proc=run(runtime,images/"hybrid","verifier",["python3","-I","-c",program,str(stage)],mounts,
                     input=json.dumps(support).encode())
        if proc.returncode:
            raise RuntimeError("Hybrid reference preflight R"+str(stage)+": "+proc.stderr.decode(errors="replace")[-1200:])
        stages.append(json.loads(proc.stdout))
    return {"files":files,"stages":stages}
