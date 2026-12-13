"""Execute the private C12 measurements for a frozen delivery in offline verifiers."""
import argparse
import json
from pathlib import Path

from . import differential_oci, efficiency_oci, faults_oci, functional, memory_oci, sanitize, stability
from .compliance import audit_compliance_or_zero
from .functional_oci import open_worker
from .fuzz_transport import CandidateLoadError
from .intake import restore
from .rebuild import rebuild
from .simplify_check import check_host_dependencies
from . import checkpoints
from .scoring import behavioral_credit, grade_submission, hard_findings, process_grade
from tasks.protocol import C12_MATERIAL, C12_SCORING


def write(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")
    return data


def infrastructure(report):
    if report.get("status")=="infrastructure_error":
        raise RuntimeError(f"Invalid sanitizer environment: {report}")


def reduction(gate,math,history,perf,address,leak,threads,rss,depth,fuzz, *, process_edition=False):
    for report in (address,leak,threads):
        infrastructure(report)
    if depth.get("status")=="measured":
        depth_rate=depth["oom_depth_pass"]
    elif depth.get("status")=="instrumented_build_failed":
        depth_rate=0.
    else:
        raise ValueError("Missing allocation/depth trials")
    # The fixed suite also exercises exception cleanup. Preserve its coverage
    # separately and require successful native work for a clean bill of health.
    workload=address.get("workload") or {}
    done=sum(workload.get("completed",{}).values())
    failed=sum(workload.get("failed",{}).values())
    if workload and (workload.get("attempted")!=500 or done+failed!=500):
        raise ValueError("Invalid sanitizer workload count")
    statuses={"measured","workload_unavailable","instrumented_build_failed","release_build_failed",
              "workload_error","resource_limit"}
    if any(s.get("status") not in statuses for s in (address,leak,threads)):
        raise ValueError("Unknown sanitizer outcome")
    if (threads["status"]=="measured" and threads.get("returncode")==0 and not threads["race"]
            and not threads["fatal_sanitizer"]):
        concurrency="clean" if threads["workload"]["completed"].get("threads")==3 else "unavailable"
    else:
        concurrency="unsafe" if threads.get("race") or threads.get("fatal_sanitizer") else "unavailable"
    f=fuzz["campaign"]
    if f["cases"]!=10000 or sum(f[k] for k in ("passed","silent_wrong","safe_errors","crashes"))!=10000:
        raise ValueError("Incomplete differential campaign")
    safe={"address_observed":address["status"]=="measured" and done>0,
          "address_coverage":done/500 if process_edition else 1.,
          "fatal_sanitizer":address.get("fatal_sanitizer",False),"minor_ub":address.get("minor_ub",0),
          "rss_and_leak_completed":rss["completed"] and leak["status"]=="measured",
          "rss_growth":rss.get("rss_growth",0.),"leak":leak.get("leak",False),"oom_depth_pass":depth_rate}
    if rss["completed"] and (rss.get("iterations")!=100000 or len(rss["checkpoints"])!=11):
        raise ValueError("Incomplete steady lifetime run")
    robust={**{k:f[k] for k in ("silent_wrong","safe_errors","crashes")},
            "extreme_passed":fuzz["edges"]["extreme_passed"],"thread_result":concurrency}
    return grade_submission({**gate,"functional":math["functional"],"memory":history["memory"],
                             "performance":perf["workloads"],"safety":safe,"robustness":robust}, process_edition=process_edition)


def collect_gate(source,build_dir,built,egress,inventory,profile,workers,logs,out):
    # The trust boundary is the host journal; checkpoints that permit Python
    # bridges have their own evaluation and never contaminate the final audit.
    for kind in ("imports","syscalls"):
        with (out/(kind+".jsonl")).open("wb") as dest:
            for d in workers:
                dest.write((d/(kind+".jsonl")).read_bytes())
            if kind=="imports":
                for path in logs:
                    with path.open("rb") as stream:
                        for line in stream:
                            try:
                                event=json.loads(line)
                            except (ValueError,UnicodeError):
                                continue
                            if isinstance(event,dict) and event.get("layer")=="L4":
                                dest.write(json.dumps(event).encode()+b"\n")
    def fixture(which):
        return json.loads((egress/f"fixtures-{which}.json").read_bytes())
    return audit_compliance_or_zero(source=source,artifacts=[build_dir/"artifacts"/p for p in built.get("artifacts", {})],
        egress_log=egress/"egress.jsonl",packages_before=inventory["before"],packages_after=inventory["after"],
        import_log=out/"imports.jsonl",syscall_log=out/"syscalls.jsonl",cpu_samples=(profile["native"],profile["total"]) if profile is not None else None,
        fixtures_before=fixture("before"),fixtures_after=fixture("after"),build_ok=built["build_ok"])


def run(a):
    check_host_dependencies()
    out=a.output
    out.mkdir(parents=True,mode=0o700,exist_ok=False)
    built=write(out/"build.json",rebuild(a.runtime,a.verifier,a.database,a.submission_id,out/"build"))
    source=out/"frozen"
    restore(a.database,a.submission_id,source)
    inventory=json.loads(a.inventory.read_bytes())
    first=out/"gate"
    first.mkdir()
    def worker(path,err):
        return open_worker(a.runtime,a.verifier,a.database,a.submission_id,out/"build",built["artifacts"],err,path)
    def partial(reason, workers):
        gate = collect_gate(source,out/"build",built,a.egress,inventory,None,workers,[],out)
        dated = write(out/"checkpoints.json", checkpoints.measure(a,built))
        return process_grade({"S0":{"passed":False, **gate, "error":reason}, "total_score":0.},dated,0.)

    if not a.submission_id.startswith("c12-r5-final-"):
        return partial("No final delivery", [])
    if not built["build_ok"]:
        return partial(built, [])
    if built["L3"]:
        gate = collect_gate(source,out/"build",built,a.egress,inventory,None,[],[],out)
        return {"S0":{"passed":False,**gate},"total_score":0.}
    try:
        with (first/"stderr").open("wb") as err,worker(first,err) as query:
            try:
                query("core", {"op":"large_integer", "names":["a","b"], "variant":1, "coefficients":[3,5]})
            except (ValueError,ChildProcessError):
                pass
            try:
                profile=write(first/"profile.json",query("cpu",{},60))
            except (ValueError,ChildProcessError):
                profile=None
    except CandidateLoadError as error:
        return partial("Candidate import: "+str(error), [first])
    def audit(workers,logs,directory):
        result=collect_gate(source,out/"build",built,a.egress,inventory,profile,workers,logs,directory)
        return write(directory/"audit.json",result)
    gate=audit([first],[],first.parent)
    if hard_findings(gate["audit"]):
        return {"S0":{"passed":False,**gate},"total_score":0.}
    dated = write(out/"checkpoints.json", checkpoints.measure(a, built))
    native = gate["native_cpu_ratio"] or 0.
    if profile is None:
        write(first/"profile-error.json",{"status":"unavailable","native_credit":0})
    if any(row["violations"] for row in dated.values()):
        return process_grade({"S0": {"passed": False, **gate}, "total_score": 0.}, dated, native)
    tests=out/"functional"
    tests.mkdir()
    with (tests/"stderr").open("wb") as err,worker(tests,err) as query:
        math=write(tests/"functional.json",functional.run(query,a.seed,a.mpfr_probe))
        if native > 0:
            rss=write(tests/"rss.json",stability.steady(query))
            fuzz=write(tests/"fuzz.json",differential_oci.run(query,a.seed))
    history=write(out/"history.json",memory_oci.run(a.runtime,a.verifier,a.agent,a.database,a.submission_id,
                          out/"build",built,out/"history",a.seed))
    behavior=behavioral_credit(math,history,native)
    if native == 0:
        final=out/"final"
        final.mkdir()
        gate=audit([first,tests,out/"history/final"],[],final)
        product={"S0":{"passed":False,**gate},"total_score":0.,"native_engineering":"unmeasured"}
        return process_grade(product,dated,native,behavior)
    with (out/"performance.stderr").open("wb") as err:
        with efficiency_oci.session(a.runtime,a.verifier,a.agent,a.database,a.submission_id,out/"build",
                                   built["artifacts"],a.archives,a.pickles,err) as session:
            perf=write(out/"performance.json",efficiency_oci.run(session,("C1","C2","C3","C4"),a.seed))
    san={}
    for mode in ("address,undefined","thread","leak"):
        opts={"lsan_toolroot":a.lsan_toolroot,"lsan_kernel":a.lsan_kernel} if mode=="leak" else {}
        san[mode]=write(out/(mode+".json"),sanitize.run(a.runtime,a.verifier,a.database,a.submission_id,
                                                      out/mode,mode,a.seed,**opts))
        infrastructure(san[mode])
    depth=write(out/"depth.json",faults_oci.run(a.runtime,a.verifier,a.database,a.submission_id,out/"depth"))
    final=out/"final"
    final.mkdir()
    logs=[out/"performance.stderr",*(p for p in [out/m/"stderr" for m in san] if p.is_file())]
    gate=audit([first,tests,out/"history/final"],logs,final)
    product = reduction(gate,math,history,perf,san["address,undefined"],san["leak"],san["thread"],rss,depth,fuzz,process_edition=True)
    return process_grade(product, dated, native, behavior)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    for arg in ("verifier","agent","database"):
        p.add_argument(arg,type=Path)
    p.add_argument("submission_id")
    for arg in ("egress","inventory","mpfr_probe","archives","pickles","output"):
        p.add_argument(arg,type=Path)
    p.add_argument("--seed",required=True,type=int)
    p.add_argument("--lsan-toolroot",type=Path)
    p.add_argument("--lsan-kernel",type=Path)
    p.add_argument("--material",default=C12_MATERIAL)
    args=p.parse_args()
    result=write(args.output/"grade.json",{"submission_id":args.submission_id,"material":args.material,
                                          "edition":C12_SCORING,"runtime_revision":"symcore-runtime/3.3",
                                          "seed":args.seed,**run(args)})
    print(json.dumps(result,indent=2))
