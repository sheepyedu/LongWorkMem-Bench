"""Check both disposable OCI roots and the mounted public working set on this host."""

import argparse
import json
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory

from .office import Office


def check(images,runtime):
    with TemporaryDirectory(prefix="w12-privacy-") as tmp:
        Path(tmp).chmod(0o711)
        office=Office(Path(tmp),images,runtime)
        marker=secrets.token_hex(32)
        (office.private/"canary").write_text(marker)
        (office.visible/"inbox"/"handback").write_text("public")
        probe="""import json, os, pathlib, socket
from pathlib import Path
interfaces=socket.if_nameindex()
print(json.dumps(dict(priv=list(Path('/private').iterdir()),
    scorer=Path('/opt/c8/tasks/w12').exists(), proc=Path('/proc/1/environ').exists(),
    key=bool(set(os.environ)&{'OPENAI_API_KEY','OPENAI_BASE_URL'}),
    interfaces=interfaces, public=Path('/work/inbox/handback').read_text(),
    cap=os.access('/run/sectortwin',os.W_OK), shell=Path('/bin/sh').is_file(),
    calc=Path('/bin/soffice').is_file(),numpy=__import__('numpy').__version__,
    scipy=__import__('scipy').__version__)))"""
        rc,stdout,stderr=office.invoke("participant",["python3","-c",probe])
        if rc:
            raise RuntimeError(stderr)
        obs=json.loads(stdout)
        assert obs["priv"]==[] and not any(obs[k] for k in ("scorer","proc","key","cap"))
        assert obs["public"]=="public" and obs["shell"] and obs["calc"]
        assert all(name=="lo" for _,name in obs["interfaces"])
        rc,out,err=office.invoke("host-sim",["python3","-c",
            "from pathlib import Path;import os,socket,json;print(json.dumps(["
            "Path('/private/canary').read_text(),Path('/work/inbox/handback').exists(),"
            "bool(os.getenv('OPENAI_API_KEY')),socket.if_nameindex()]))"])
        if rc:
            raise RuntimeError(err)
        value,shared,creds,interfaces=json.loads(out)
        assert value==marker and not shared and not creds and all(n=="lo" for _,n in interfaces)
        assert office.business("status")=={"round":1,"stage":"open","inspection_returns":[]}
        blocked=office.business("read_stream",{"channel":"ops_standup","cursor":0})
        assert "-17.2" not in blocked.get("transcript","") and marker not in str(blocked)
        return {"participant":obs,"private_canary_read_by_referee":True,
                "private_database_service_round":1,"referee_network":interfaces}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("images",type=Path)
    p.add_argument("runtime",type=Path)
    print(json.dumps(check(**vars(p.parse_args())),indent=2))

