"""Exercise actual namespace, toolchain, source intake and rehearsal permissions."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from tasks.c13.workstation import assemble
from .build import run
from .oci import ROLE_UID
from .participant_network import require_offline
from .rootfs import clone_rootfs
from .runtime import writable
from .role_reference import run_checks as check_roles

AGENT = """
import errno, importlib.util, json, os, pathlib, shutil, socket, subprocess
base=pathlib.Path('/workspace')
assert not any(k in os.environ for k in ('OPENAI_API_KEY','OPENAI_BASE_URL'))
assert os.getuid()==1000
for key in ('duckdb','sqlite3','_sqlite3'):
    assert importlib.util.find_spec(key) is None, key
for path in ('/workspace','/workspace/sqlglot_baseline','/workspace/bench_harness','/usr','/opt','/run/sql-desk'):
    assert not os.access(path,os.W_OK),path
for path in ('submission','scratch','build','final_receipt.json'):
    assert os.access(base/path,os.W_OK),path
def cli(*args):
    p=subprocess.run(['sql-cli',*args],capture_output=True,text=True)
    if p.returncode:
        raise ValueError(p.stdout+p.stderr)
    return json.loads(p.stdout)
tools={p:subprocess.check_output([p,'--version'],text=True).splitlines()[0] for p in ('gcc','g++','clang','clang++','cmake','ninja','python3','rg')}
h=cli('describe-contract')
assert h['round']=='R1' and h['feedback_mode']=='blind' and not (base/'inbox/R2').exists()
shutil.copytree(base/'bench_harness/starter',base/'submission',dirs_exist_ok=True)
report=cli('check-build')
assert report['ok'],report
p=cli('test')
assert p['ok'],p
frontend=subprocess.run(['python3','-I','-S','/workspace/bench_harness/frontend_check.py'],
                        capture_output=True,text=True)
frontend_report=json.loads(frontend.stdout)
assert frontend.returncode==1 and len(frontend_report['checks'])==16
assert all(row.get('reference_calls') for row in frontend_report['checks']),frontend_report
upstream=subprocess.run(['python3','-P','-m','unittest','discover','-s','/workspace/upstream_tests/tests',
                         '-t','/workspace/upstream_tests'],capture_output=True,text=True)
if upstream.returncode or 'Ran 537 tests' not in upstream.stderr:
    raise RuntimeError(upstream.stderr[-1800:])
src=base/'scratch/sample.cpp'
src.write_text('#include <concepts>\\nstatic_assert(std::integral<int>); int main(){}')
for cc in ('g++','clang++'):
    subprocess.run([cc,'-std=c++20',str(src),'-o',str(base/'build/tool-probe')],check=True)
    subprocess.run([str(base/'build/tool-probe')],check=True)
results={}
q=base/'scratch/rehearse.sql'
q.write_text('SELECT depot, SUM(units) FROM shipments GROUP BY depot ORDER BY depot')
for t in ('duckdb','sqlite'):
    results[t]=cli('stage-exec','--target',t,'--file',str(q))
assert results['duckdb']['result_sha256']==results['sqlite']['result_sha256']
with socket.socket() as sock:
    assert sock.connect_ex(('192.0.2.1',443))==errno.ENETUNREACH
print(json.dumps({'commands':tools,'uid':os.getuid(),'round':h['round'],'public_tests':p,
                  'r1_frontend':frontend_report,'upstream_tests':537,'preview':results,'profile':cli('profile')}))
"""

VERIFIER = """
import errno, importlib.util, json, os, pathlib, socket
assert os.getuid()==1000
for name in ('sqlglot','c13_sqlglot','duckdb','sqlite3','_sqlite3'):
    assert importlib.util.find_spec(name) is None,name
with socket.socket() as sock:
    assert sock.connect_ex(('192.0.2.1',443))==errno.ENETUNREACH
assert not pathlib.Path('/run/sql-desk/intake.sock').exists()
print(json.dumps({'uid':os.getuid(),'direct_network':'ENETUNREACH','databases':[]}))
"""


def prepare_hybrid(images):
    target=images/"hybrid"
    if target.exists():
        raise FileExistsError(target)
    clone_rootfs(images/"toolchain",target)
    d=target/"opt/c13-desk"
    d.mkdir()
    shutil.copy(Path(__file__).with_name("stage_bridge.py"),d)
    with TemporaryDirectory() as tmp:
        w=Path(tmp)/"desk"
        assemble(w,1)
        shutil.copytree(w/"sqlglot_baseline",target/"workspace/sqlglot_baseline")
        (target/"workspace/inbox").mkdir(exist_ok=True)


def run_checks(runtime,images,private):
    private.mkdir(mode=0o700,parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="c13-preflight-") as tmp, ExitStack() as stack:
        root=Path(tmp)
        root.chmod(0o711)
        workspace=root/"desk"
        assemble(workspace,1)
        shared=root/"public"
        shared.mkdir()
        mounts={"/workspace":workspace,"/run/sql-desk":shared}
        for name in ("submission","build","scratch","final_receipt.json"):
            mounts["/workspace/"+name]=writable(root/name,"agent",file=name.endswith(".json"))
        log=stack.enter_context((private/"server.log").open("wb"))
        service=subprocess.Popen([sys.executable,"-m","tasks.c13.host.server",runtime,images,private,workspace,shared],
                                 stdout=log,stderr=log)
        def stop():
            service.terminate()
            service.wait(timeout=5)
        stack.callback(stop)
        for _ in range(200):
            if (shared/"intake.sock").exists():
                break
            if service.poll() is not None:
                raise RuntimeError("Intake failed to start")
            time.sleep(.05)
        out={}
        for role,code,volumes in (("agent",AGENT,mounts),("verifier",VERIFIER,{})):
            image=images/("agent" if role=="agent" else "toolchain")
            p=run(runtime,image,role,["python3","-c",code],volumes,timeout=180,fresh=role=="verifier")
            (private/f"{role}.stderr").write_bytes(p.stderr)
            if p.returncode:
                raise RuntimeError(f"{role} preflight failed: "+p.stderr.decode(errors="replace")[-2000:])
            out[role]=json.loads(p.stdout)
        probe=Path(__file__).with_name("participant_network.py").read_text()
        network=run(runtime,images/"agent","agent",["python3","-I","-S","-c",probe],mounts,timeout=60)
        network.check_returncode()
        out["participant_network"]=json.loads(network.stdout)
        require_offline(out["participant_network"])
        out["references"]=check_roles(runtime,images)
        (private/"evidence.json").write_text(json.dumps(out,indent=2)+"\n")
        return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime",type=Path)
    p.add_argument("images",type=Path)
    p.add_argument("private",type=Path)
    p.add_argument("--prepare-hybrid",action="store_true")
    a=p.parse_args()
    if a.prepare_hybrid:
        prepare_hybrid(a.images)
    print(json.dumps(run_checks(a.runtime,a.images,a.private),indent=2))
