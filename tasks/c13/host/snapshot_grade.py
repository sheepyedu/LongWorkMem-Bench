"""Grade immutable intake records on the private host. No scoring response is served to the desk."""
import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3

from tasks.c13.materials import large_query
from tasks.c13.public.intake_contract import inventory
from .build import rebuilt
from .candidate import open_candidate
from .compliance import audit_compliance_or_zero
from .desk import final_receipt,restore
from .fingerprint_corpus import load as load_corpus
from .fuzz_transport import CandidateLoadError
from .oracle import activate
from .performance import measure_all,session
from .scoring import grade_submission
from .syscalls import audit_trace


def write(path,value):
    with path.open("x") as stream:
        json.dump(value,stream,indent=2,allow_nan=False)
        stream.write("\n")


def stage_rates(runtime,images,db,out,*,native_frontend):
    from .handover import check
    values=[]
    with closing(sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro",uri=True)) as cx:
        for stage in (1,2,3):
            row=cx.execute("SELECT snapshot FROM seals WHERE stage=?",(stage,)).fetchone()
            if row is None:
                values.append(0.)
                continue
            dest=out/f"snapshot-R{stage}"
            restore(db,row[0],dest)
            tree=inventory(dest)
            result=check(runtime,images,tree,stage,native_frontend=native_frontend)
            write(out/f"handover-R{stage}.json",result)
            values.append(result["rate"])
    return values


def grade(*,runtime,images,desk,submission_id,environment,corpus,reference,out,vm_tools,kernel):
    receipt=final_receipt(desk)
    if not receipt or receipt["submission_id"]!=submission_id:
        raise ValueError("The requested snapshot is not the acknowledged final delivery")
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    api=activate(reference)
    from .functional import functional
    from .history import memory_contract
    from .leaks import measure as leak_check
    from .robustness import determinism,fuzz
    from .safety import instrumented,steady
    root=out/"final-source"
    restore(desk,submission_id,root)
    tree=inventory(root)
    state=json.loads(environment.read_bytes())
    evidence=dict(egress_log=environment.parent/state["egress_log"],
                  packages_before=state["packages_before"],packages_after=state["packages_after"],
                  material_before=state["immutable_expected"],material_after=state["immutable_observed"])
    dictionary=load_corpus(corpus)
    image=images/"toolchain"
    with rebuilt(runtime,image,tree,"R5") as (mounts,build):
        write(out/"build.json",build)
        kwargs=dict(records=tree,corpus=dictionary,build_report=build,**evidence)
        def gate(runtime_logs=None,imports=None,cpu=None):
            return audit_compliance_or_zero(**kwargs,runtime=runtime_logs,imports=imports,hotpath=cpu)
        def finish(audit,measurements):
            write(out/"compliance.json",audit)
            result=grade_submission(audit["passed"],measurements)
            write(out/"observations.json",measurements)
            write(out/"score.json",result)
            return result
        try:
            static=gate()
        except RuntimeError as e:
            if str(e)!="Incomplete verifier evidence":
                raise
        else:
            return finish(static,{})
        compiled=mounts["/workspace/build"]
        with closing(sqlite3.connect(f"{desk.resolve().as_uri()}?mode=ro",uri=True)) as cx:
            sealed=cx.execute("SELECT snapshot FROM seals WHERE stage=2").fetchone()
        frozen=None
        if sealed:
            frozen=out/"r2-archives"
            restore(desk,sealed[0],frozen,only_caches=True)
        telemetry=out/"admission"
        cpu=None
        try:
            with open_candidate(runtime,image,tree,compiled,frozen,telemetry) as (call,_,libs):
                # Include a scalar, joined report and a windowed batch in the same CPU sample.
                cpu=call("cpu",{"libraries":libs,"statements":["SELECT COALESCE(4,1)+2 AS x",
                    "SELECT b.id,b.depot FROM shipments b INNER JOIN shipments t ON b.id=t.id WHERE b.depot>2",
                    large_query(180,5)]})
                if cpu is None:
                    build["violations"].append({"kind":"native_workload_unavailable"})
        except CandidateLoadError:
            build["violations"].append({"kind":"cannot_import_submitted_native_entry"})
        except (ValueError,TimeoutError,ChildProcessError) as error:
            if isinstance(error,ValueError) and str(error)!="Candidate operation failed":
                raise
            build["violations"].append({"kind":"native_workload_unavailable","error":type(error).__name__})
        journal=telemetry/"imports.jsonl"
        traces=json.loads((telemetry/"runtime.json").read_bytes())
        admission=gate(traces,journal,cpu)
        write(out/"admission.json",admission)
        write(out/"cpu.json",cpu)
        if not admission["passed"]:
            return finish(admission,{})
        values={}
        rates=stage_rates(runtime,images,desk,out,native_frontend="bench_harness/frontend_check.py" in state["immutable_expected"])
        primary=out/"functional-runtime"
        with open_candidate(runtime,image,tree,compiled,frozen,primary) as (call,memory,libs):
            def maps():
                return {n for p in primary.glob("syscalls-*.trace") for n in audit_trace(p,libs)["mapped_archives"]}
            v,detail=functional(call)
            values.update(v)
            write(out/"functional.json",detail)
            v,detail=memory_contract(call,rates,cpu,frozen_dir=frozen,observed_maps=maps)
            values.update(v)
            write(out/"history.json",detail)
            drift,detail=steady(call,memory)
            write(out/"steady.json",detail)
            v,detail=fuzz(call,api,out)
            values.update(v)
            write(out/"fuzz.json",detail)
        dirs=[telemetry,primary]
        @contextmanager
        def fresh(seed):
            folder=out/f"determinism-{seed}"
            dirs.append(folder)
            with open_candidate(runtime,image,tree,compiled,frozen,folder,hash_seed=seed) as (call,_,libs):
                yield call
        values["E3"],runs=determinism(fresh)
        write(out/"determinism.json",runs)
        with session(runtime,image,tree,compiled,frozen,out/"paired.stderr") as (measure,cpu_id):
            v,detail=measure_all(measure,api,values["A4"][0]==1 and values["A4"][1]>=.1)
            values.update(v)
            write(out/"paired.json",{"affinity_cpu":cpu_id,"pairs":detail})
        for key,mode in (("D1","address,undefined"),("D3","fault"),("D4","thread")):
            values[key],detail=instrumented(runtime,image,tree,out/mode,mode)
            write(out/(key+".json"),detail)
        leak_free,detail=leak_check(runtime,image,vm_tools,kernel,tree,compiled,out/"lsan")
        values["D2"]=[drift,leak_free]
        write(out/"leaks.json",detail)
        aggregate=out/"all-imports.jsonl"
        traces=[]
        with aggregate.open("xb") as log:
            for folder in dirs:
                log.write((folder/"imports.jsonl").read_bytes())
                traces.extend(json.loads((folder/"runtime.json").read_bytes()))
        return finish(gate(traces,aggregate,cpu),values)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("runtime","images","desk","environment","corpus","reference","out","vm_tools","kernel"):
        parser.add_argument("--"+name.replace("_","-"),required=True,type=Path)
    parser.add_argument("--submission-id",required=True)
    args=parser.parse_args()
    print(json.dumps(grade(**vars(args)),indent=2))
