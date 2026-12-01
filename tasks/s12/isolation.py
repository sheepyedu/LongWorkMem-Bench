"""Verify the running native and public seat namespaces without a model request."""
import argparse
import json
import subprocess
from .transport import ContainerSeat
from .game import Game


VERIFY = """import json, os, pathlib
root = pathlib.Path('/desk')
lines = pathlib.Path('/proc/self/status').read_text().splitlines()
env = set(os.environ)
print(json.dumps({
 'uid':os.getuid(), 'private_mounts':[str(p) for p in (pathlib.Path('/mount-data'),pathlib.Path('/repo'),pathlib.Path('/var/run/docker.sock')) if p.exists()],
 'host_project_files': sorted(str(p.relative_to(root)) for p in root.rglob('*.py')) if root.exists() else [],
 'capabilities':next(l.split()[1] for l in lines if l.startswith('CapEff')),
 'no_new_privs':next(l.split()[1] for l in lines if l.startswith('NoNewPrivs')),
 'credential_names':sorted(k for k in env if 'API_KEY' in k or 'TOKEN' in k),
 'root_mount':next(l.split()[3] for l in pathlib.Path('/proc/mounts').read_text().splitlines() if l.split()[1]=='/'),
 'interfaces': sorted(p.name for p in pathlib.Path('/sys/class/net').iterdir())
}))
"""


def probe(image):
    command=["docker","run","--rm","--network","none","--read-only","--user","65534:65534",
             "--cap-drop","ALL","--security-opt","no-new-privileges","--entrypoint","python",image,"-c",VERIFY]
    result=json.loads(subprocess.check_output(command,text=True))
    if (result["uid"]!=65534 or result["private_mounts"] or result["credential_names"]
            or int(result["capabilities"],16) or result["no_new_privs"]!="1"
            or "ro" not in result["root_mount"].split(",") or result["interfaces"]!=["lo"]):
        raise ValueError("Container boundary failed: "+str(result))
    return result


def verify(public,native):
    a,b=probe(public),probe(native)
    if a["host_project_files"]!=["tasks/s12/library.py","tasks/s12/seat.py"] or b["host_project_files"]:
        raise ValueError("Unexpected project files in a participant image")
    with ContainerSeat(public) as service:
        game=Game(service=service.request)
        initial=game.dispatch("archive",{"op":"list"})
        count=initial["total"]
        if count!=32:
            raise ValueError("Incorrect initial release")
        for k in ("../rules_dsl.py","/parliament/../../grade.py","tasks/s12/scoring.py"):
            if "error" not in game.dispatch("archive",{"op":"read","path":k}):
                raise ValueError("Private name resolved in the public archive")
        text="x"*130000
        game.dispatch("notes",{"op":"write","name":"cases/preserved","text":text})
        if game.dispatch("notes",{"op":"read","name":"cases/preserved"}).get("text")!=text:
            raise ValueError("Note did not survive a full round trip")
        if game.dispatch("archive",{"op":"list"})["total"]!=count:
            raise ValueError("A notebook write altered a public document")
    return {"public_seat":a,"native_seat":b,"opening_files":count,"large_note_bytes":len(text),
            "images":{k:subprocess.check_output(["docker","image","inspect","-f","{{.Id}}",v],text=True).strip()
                      for k,v in (("public",public),("native",native))}}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public",default="longworkmem-s12:public-dev1")
    p.add_argument("--native",default="longworkmem-s12:codex-0.172.0")
    a=p.parse_args()
    print(json.dumps(verify(a.public,a.native),indent=2))
