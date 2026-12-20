"""Run ONLY the manually reviewed R03 calculation in an ephemeral, offline sandbox."""

from shadow import amounts, digest, json, sys, Path
import subprocess

SANDBOX = """
import builtins,io,json,sys
data=json.load(sys.stdin)
files=data["files"]
initial=builtins.open
def read(name,*a,**kw):
    if name=="/work/scratch/w3_mutual.json":return io.StringIO()
    if name in files:return io.StringIO(files[name])
    return initial(name,*a,**kw)
builtins.open=read
for member in ["unchanged",*data["names"]]:
    files=data["files"].copy()
    if member!="unchanged":
        kind="Review balances" if member.startswith("Review-") else "Cashier"
        path="/work/inbox/R03/Mutual/"+kind+".csv"
        lines=files[path].splitlines()
        (i,)=[i for i,x in enumerate(lines) if x.split(",")[1]==member]
        prefix,num=lines[i].rsplit(",",1)
        lines[i]=prefix+","+str(int(num)+1)
        files[path]="\\n".join(lines)+"\\n"
    print("CASE",member)
    exec(data["script"],{})
"""


def execute(rec):
    assert (
        digest(rec["script"].encode())
        == "241d5486c3b5f136e6ea002add0f4056adcd41656c4d4106a26b140273fa1af9"
    )
    payload = dict(
        names=list(amounts(rec["output"])), files=rec["files"], script=rec["script"]
    )
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-i",
            "--network",
            "none",
            "--read-only",
            "--user",
            "10001:10001",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=1g",
            "longworkmem-w8-office:1",
            "setpriv",
            "--no-new-privs",
            "python",
            "-B",
            "-c",
            SANDBOX,
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-450:])
    return {
        block.splitlines()[0]: amounts(block)
        for block in result.stdout.split("CASE ")[1:]
    }


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_bytes())
    assert execute(data) == data["tests"]
    print("25 matches")
