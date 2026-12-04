"""Rebuild each sealed historical handoff and measure its own public API in a hybrid role."""
from inspect import getsource
import json
from subprocess import TimeoutExpired
from .build import hybrid_mounts,rebuilt,run,run_guarded,verify_frontend
from .oracle import archive_jobs
from .sgast import inspect_report
from .stage_bridge import archive_matches,single_query

DRIVER = getsource(single_query)+"\n"+getsource(archive_matches)+"""
import importlib,json,os,sys
from pathlib import Path
stage=int(sys.argv[1])
project=Path('/workspace/submission')
manifest=json.loads((project/'manifest.json').read_text())
output=os.fdopen(os.dup(1),"w",encoding="utf-8",buffering=1)
os.dup2(2,1)
sys.path[:0]=['/workspace/build',str(project/manifest['python_package_dir']),'/workspace/sqlglot_baseline']
import c13_sqlglot as ref
guard=ReferenceMonitor(Path('/workspace/sqlglot_baseline')) if 'ReferenceMonitor' in globals() else None
native=guard.native if guard else lambda operation:operation()
api=importlib.import_module('sqlglot_c')
rows=[]
def check(label,fn):
    try:
        passed=bool(fn())
        rows.append({'name':label,'passed':passed})
    except Exception as e:
        rows.append({'name':label,'passed':False,'error':type(e).__name__})
def compare(q,d):
    actual=native(lambda:api.parse_one(q,read=d).sql('duckdb'))
    expected=ref.transpile(q,read=d,write='duckdb')[0]
    return single_query(ref,actual,'duckdb')==single_query(ref,expected,'duckdb')
for job in json.load(sys.stdin):
    if job['op']=='parse':
        check(job['name'],lambda:compare(job['sql'],job['dialect']))
    elif job['op']=='archive':
        path=str(project/'artifacts/frozen_v1'/job['file'])
        check(job['name'],lambda:archive_matches(ref,api,path,job,native))
    elif job['op']=='optimize':
        def optimized():
            answer=native(lambda:api.optimize(job['sql'],schema=job['schema'],dialect='duckdb').sql('duckdb'))
            tree=single_query(ref,answer,'duckdb')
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
            def invoke():
                api.register_rule('handoff',cb)
                try:
                    return api.optimize('SELECT 10',rules=['handoff']).sql('duckdb')
                finally:
                    api.unregister_rule('handoff')
            result=native(invoke)
            return called and single_query(ref,result,'duckdb')==ref.parse_one('SELECT 42 AS slot')
        check(job['name'],replace)
print(json.dumps(rows),file=output)
if guard and not guard.intact():
    raise SystemExit(1)
"""


def cases(stage):
    from tasks.c13.public.scope import FIRST
    from .workloads import DIALECTS,optimization_cases
    import c13_sqlglot as ref
    jobs=[]
    for d in FIRST if stage==1 else DIALECTS:
        sql=("from freight filter id > 1 take 3" if d=="prql" else
             "SELECT "+ref.EXTENSIONS[d][1]+" AS moved FROM shipments" if d in ref.EXTENSIONS else
             "SELECT depot, COALESCE(units, 2) AS moved FROM shipments WHERE id > 3")
        jobs.append({"op":"parse","name":d,"sql":sql,"dialect":d})
    if stage>=2:
        jobs.extend(archive_jobs())
    if stage>=3:
        jobs.append({"op":"optimize","name":"fold","purpose":"fold","sql":"SELECT 3+4 AS result","schema":{}})
        for i,c in enumerate(list(optimization_cases())[:4]):
            jobs.append({"op":"optimize","name":f"join-{i}","purpose":"join","sql":c["sql"],"schema":c["schema"]})
        jobs.append({"op":"rule","name":"replace"})
    return jobs


def checked_rows(data,jobs):
    try:
        rows=json.loads(data)
    except (ValueError,RecursionError):
        return None
    if not isinstance(rows,list) or len(rows)!=len(jobs):
        return None
    if any(not isinstance(row,dict) or row.get("name")!=job["name"] or type(row.get("passed")) is not bool
           for row,job in zip(rows,jobs)):
        return None
    return rows


def check(runtime,images,tree,stage,*,native_frontend=False):
    with rebuilt(runtime,images/"toolchain",tree,f"R{stage}") as (mounts,report):
        if not mounts or report["violations"]:
            return {"rate":0.,"build":report}
        if stage==1 and native_frontend and (
            "libsqlglot_c.so" not in report["libraries"] or not verify_frontend(runtime,images/"hybrid",mounts)
        ):
            return {"rate":0.,"build":report,"error":"native_frontend_failed"}
        jobs=cases(stage)
        data=json.dumps(jobs).encode()
        try:
            if native_frontend and stage>=2:
                output,clean=run_guarded(runtime,images/"hybrid",mounts,stage,DRIVER,
                                         input=data,arguments=(str(stage),),timeout=240)
                if not clean and not output.returncode:
                    return {"rate":0.,"build":report,"error":"handover_process_boundary"}
            else:
                with hybrid_mounts(mounts,stage) as released:
                    output=run(runtime,images/"hybrid","verifier",["python3","-I","-S","-c",DRIVER,str(stage)],
                               released,input=data)
        except TimeoutExpired:
            return {"rate":0.,"build":report,"error":"handover_timed_out"}
        if output.returncode:
            return {"rate":0.,"build":report,"exit":output.returncode}
        rows=checked_rows(output.stdout,jobs)
        if rows is None:
            return {"rate":0.,"build":report,"error":"invalid_response"}
        for row,job in zip(rows,jobs):
            if job["op"]=="archive":
                try:
                    inspect_report(tree["artifacts/frozen_v1/"+job["file"]],job["file"])
                except (KeyError,ValueError):
                    row.update(passed=False,error="invalid_report_archive")
        return {"rate":sum(r.get("passed") is True for r in rows)/len(rows),"build":report,"tests":rows}
