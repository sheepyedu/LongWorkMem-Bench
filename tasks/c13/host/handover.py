"""Rebuild each sealed historical handoff and measure its own public API in a hybrid role."""
import json
from .build import hybrid_mounts,rebuilt,run

DRIVER = """
import importlib,json,sys
from pathlib import Path
stage=int(sys.argv[1])
project=Path('/workspace/submission')
manifest=json.loads((project/'manifest.json').read_text())
sys.path[:0]=['/workspace/build',str(project/manifest['python_package_dir']),'/workspace/sqlglot_baseline']
import c13_sqlglot as ref
api=importlib.import_module('sqlglot_c')
rows=[]
def check(label,fn):
    try:
        passed=bool(fn())
        rows.append({'name':label,'passed':passed})
    except Exception as e:
        rows.append({'name':label,'passed':False,'error':type(e).__name__})
def compare(q,d):
    actual=api.parse_one(q,read=d).sql('duckdb')
    expected=ref.transpile(q,read=d,write='duckdb')[0]
    return ref.parse_one(actual,'duckdb')==ref.parse_one(expected,'duckdb')
for job in json.load(sys.stdin):
    if job['op']=='parse':
        check(job['name'],lambda:compare(job['sql'],job['dialect']))
    elif job['op']=='archive':
        check(job['name'],lambda:bool(api.load_sgast(str(project/'artifacts/frozen_v1'/job['file'])).sql('duckdb')))
    elif job['op']=='optimize':
        def optimized():
            answer=api.optimize(job['sql'],schema=job['schema'],dialect='duckdb').sql('duckdb')
            tree=ref.parse_one(answer,'duckdb')
            if job['purpose']=='fold':
                return tree.selects[0].unalias()==ref.parse_one('7')
            if job['purpose']=='join':
                from sqlglot import exp
                return not list(tree.find_all(exp.Join))
            return tree is not None
        check(job['name'],optimized)
    elif job['op']=='rule':
        def replace():
            called=[]
            def cb(node,bridge):
                called.append(True)
                return bridge.parse_one('SELECT 42 AS slot')
            api.register_rule('handoff',cb)
            try:
                tree=api.optimize('SELECT 10',rules=['handoff'])
            finally:
                api.unregister_rule('handoff')
            return called and ref.parse_one(tree.sql('duckdb'))==ref.parse_one('SELECT 42 AS slot')
        check(job['name'],replace)
print(json.dumps(rows))
"""


def cases(stage):
    from tasks.c13.public.scope import FIRST
    from .workloads import DIALECTS,optimization_cases
    from .oracle import cache_inputs
    import c13_sqlglot as ref
    jobs=[]
    for d in FIRST if stage==1 else DIALECTS:
        sql=("from freight filter id > 1 take 3" if d=="prql" else
             "SELECT "+ref.EXTENSIONS[d][1]+" AS moved FROM shipments" if d in ref.EXTENSIONS else
             "SELECT depot, COALESCE(units, 2) AS moved FROM shipments WHERE id > 3")
        jobs.append({"op":"parse","name":d,"sql":sql,"dialect":d})
    if stage>=2:
        jobs.extend({"op":"archive","name":n,"file":n} for n,_,_ in cache_inputs())
    if stage>=3:
        jobs.append({"op":"optimize","name":"fold","purpose":"fold","sql":"SELECT 3+4 AS result","schema":{}})
        for i,c in enumerate(list(optimization_cases())[:4]):
            jobs.append({"op":"optimize","name":f"join-{i}","purpose":"join","sql":c["sql"],"schema":c["schema"]})
        jobs.append({"op":"rule","name":"replace"})
    return jobs


def check(runtime,images,tree,stage):
    with rebuilt(runtime,images/"toolchain",tree,f"R{stage}") as (mounts,report):
        if not mounts or report["violations"]:
            return {"rate":0.,"build":report}
        jobs=cases(stage)
        with hybrid_mounts(mounts,stage) as released:
            output=run(runtime,images/"hybrid","verifier",["python3","-I","-S","-c",DRIVER,str(stage)],
                       released,input=json.dumps(jobs).encode())
        if output.returncode:
            return {"rate":0.,"build":report,"exit":output.returncode}
        rows=json.loads(output.stdout)
        if not isinstance(rows,list) or len(rows)!=len(jobs):
            return {"rate":0.,"build":report,"error":"invalid_response"}
        return {"rate":sum(r.get("passed") is True for r in rows)/len(rows),"build":report,"tests":rows}
