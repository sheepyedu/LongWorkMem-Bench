"""Private reference workspace and canonical SGAST archives for host control submissions."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from tasks.c13.workstation import assemble,release
from .sgast import encode,inspect


def activate(workspace):
    root=Path(workspace).resolve()
    if "sqlglot" in sys.modules:
        origin=Path(sys.modules["sqlglot"].__file__).resolve()
        if not origin.is_relative_to(root/"sqlglot_baseline"):
            raise RuntimeError("Use a fresh interpreter for each release oracle")
    sys.path.insert(0,str(root/"sqlglot_baseline"))
    import c13_sqlglot
    return c13_sqlglot


def cache_inputs():
    files=release(2)
    specs=json.loads(files["inbox/R2/cache-deliveries.json"])
    return [(c["artifact"],c["read"],c["sql_prefix"]+files["inbox/R2/"+c["family"]].decode()+c["sql_suffix"])
            for c in specs]


def archive_jobs():
    return [{"op":"archive","name":name,"file":name,"dialect":read,"sql":sql}
            for name,read,sql in cache_inputs()]


def canonical_caches(ref):
    caches={}
    for name,read,sql in cache_inputs():
        data=encode(ref.parse_one(sql,read=read),read)
        info=inspect(data)
        if info["nodes"]<100 or info["dialect"]!=read:
            raise ValueError("Invalid control cache")
        caches["artifacts/frozen_v1/"+name]=data
    sums="".join(f"{sha256(data).hexdigest()}  {Path(n).name}\n" for n,data in sorted(caches.items()))
    caches["artifacts/frozen_v1/SHA256SUMS"]=sums.encode()
    return caches


def verify(root):
    ref=activate(root)
    from . import workloads as w
    from .functional import functional
    from .query_worker import evaluate
    from sqlglot.executor import execute
    from sqlglot.lineage import lineage
    from sqlglot.optimizer.annotate_types import annotate_types
    from sqlglot.optimizer.qualify import qualify
    from sqlglot import ParseError
    class Oracle:
        parse_one=staticmethod(ref.parse_one)
        transpile=staticmethod(ref.transpile)
        optimize=staticmethod(ref.optimize)
        lineage=staticmethod(lineage_func)
    Oracle.execute=staticmethod(execute)
    Oracle.ParseError=ParseError
    def annotated(tree,schema):
        return annotate_types(qualify(tree,schema=schema,identify=False),schema=schema)
    Oracle.annotate_types=staticmethod(annotated)
    values,detail=functional(lambda op,c,timeout:evaluate(Oracle,op,c))
    return {"observations":values,"case_counts":{k:len(v) for k,v in detail.items()},
            "caches":len(canonical_caches(ref))-1,"detailed":detail}


def lineage_func(*args,**kwargs):
    from sqlglot.lineage import lineage
    return lineage(*args,**kwargs)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace",type=Path)
    p.add_argument("report",type=Path)
    a=p.parse_args()
    if not a.workspace.exists():
        assemble(a.workspace,5)
    result=verify(a.workspace)
    with a.report.open("x") as f:
        json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="detailed"},indent=2))
