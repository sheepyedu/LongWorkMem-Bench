"""Demonstrate strategic ablation using the same binaries and independently observed choices."""
import argparse,json,shutil,subprocess
from pathlib import Path
from .control_build import build,TASK
from .portfolio import variants
from .judging import Evaluator


def prove(data,cohorts,checker,out):
    build(data)
    src=data/'portfolio/r5'
    subprocess.run(["docker","run","--rm","--network","none","--user","0","-v",f"{TASK}:/src:ro","-v",f"{src}:/out",
        "--entrypoint","sh","lwm-metasolver:dev","-ec","g++ -std=c++17 -O2 /src/author/router.cpp -o /out/select"],check=True)
    for mode in ('direct','mesh','pairs'):
        f=src/mode;f.write_text(f"#!/bin/sh\nexport ORBIT_TERMS=/release/terms\nexec /release/dispatch {mode}\n");f.chmod(0o755)
    (src/'portfolio.json').write_text(json.dumps(dict(router='select',strategies={k:k for k in ('direct','mesh','pairs')})))
    routed,fixed=variants(src,data/'variants');ev=Evaluator(cohorts,checker,out)
    rows={}
    for name,r in [('routed',routed),*zip(('direct','mesh','pairs'),fixed)]:
        rows[name]=[ev.batch(r,"routing",s,1,name+str(s))[0].utility() for s in (1,2,3)]
    mean=lambda a:sum(a)/len(a)
    best=max(mean(v) for k,v in rows.items() if k!='routed')
    score=max(0,(mean(rows['routed'])-best)/(1-best)) if best<1 else 0.
    (out/'ablation.json').write_text(json.dumps(dict(values=rows,earned=score*4),indent=2));print(rows,score*4)


if __name__=="__main__":
    import sys
    prove(*(Path(v).resolve() for v in sys.argv[1:]))
