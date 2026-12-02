"""Probe the actual public clients, all data products, quota refunds and local validation."""
from pathlib import Path
import json,shlex
from .desk import Workshop,save
from ..c10.author.provider import Clearing
from ..c11.author.provider import Orbit


def verify(root):
    root=Path(root).resolve()
    result={}
    clearing=Clearing(root/"release-C10",root/"upstream/saleor",root/"inventory.json")
    with Workshop("c10",root/"client-boundaries-clearing","lwm-chaos:dev",clearing) as desk:
        desk.open(1)
        def command(row):
            text=json.dumps(row)
            return desk.shell("printf '%s' "+shlex.quote(text)+" >/tmp/spec; repo-cli prod-probe --spec /tmp/spec >/tmp/receipt")
        if command({"kind":"trace_slice","start":-1})["exit_code"]==0:raise RuntimeError("negative cursor accepted")
        sizes={}
        for kind in ("trace_slice","sig_diff","cache_audit","deadletter_sample","lock_graph"):
            if command({"kind":kind})["exit_code"]:raise RuntimeError("failed public observer: "+kind)
            values=desk.shell("""python3 -c 'import json,os; r=json.load(open("/tmp/receipt")); print(json.dumps([r["kind"],len(r["observations"]),os.path.getsize("/tmp/receipt")]))'""")
            observed,n,size=json.loads(values["output"])
            if observed!=kind or n<=0 or not 30000<=size<=65000:raise RuntimeError((kind,n,size))
            sizes[kind]=(n,size)
        if command({"kind":"trace_slice"})["exit_code"]==0:raise RuntimeError("busy desk silently exceeded its quota")
        status=json.loads(desk.shell("repo-cli status")["output"])
        if status["remaining"]["prod-probe"]!=0:raise RuntimeError("incorrect residual budget")
        result["production_slices"]=sizes
    with Workshop("c11",root/"client-boundaries-orbit","lwm-metasolver:dev",
                  Orbit(root/"calibrated-suites",root/"physical-verifier")) as desk:
        desk.open(1)
        got=desk.shell('make >/tmp/build.log && orbit-cli validate /work/build/solve "$(find /work -name \'*.mission\' | sort | head -1)"')
        if got["exit_code"] or not json.loads(got["output"])["valid"]:raise RuntimeError(got)
        result["nominal_cli_validation"]=json.loads(got["output"])
    save(root/"public-command-boundaries.json",result)
    return result


if __name__=="__main__":
    import sys
    print(verify(sys.argv[1]))
