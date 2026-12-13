"""Grade leak evidence from the exact audited release libraries in a clean guest."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .functional_oci import stage_rebuild
from .lsan_vm import copy_runtime,run
from .sanitize import workloads
from ..plugins import stage_plugins

DRIVERS = ("sanitize_worker","core_worker","poly_worker","calculus_worker","matrix_worker",
           "plugin_worker","stability_worker","import_trap")


def classify(jobs,*,submission_timed_out=False):
    interp = jobs["interpreter"]
    try:
        startup = json.loads(interp["log"])
    except ValueError:
        startup = None
    if interp["exit"]!=0 or startup!={"interpreter_control":True}:
        return {"status":"infrastructure_error","phase":"interpreter_control"}
    if submission_timed_out:
        return {"status":"resource_limit"}
    candidate = jobs["submission"]
    log = candidate["log"]
    if "has encountered a fatal error" in log:
        return {"status":"infrastructure_error","phase":"leak_runtime"}
    detected = (candidate["exit"]==23 and "ERROR: LeakSanitizer: detected memory leaks" in log
                and "SUMMARY: LeakSanitizer:" in log)
    if not detected and (candidate["exit"]!=0 or "LeakSanitizer:" in log):
        return {"status":"workload_error","returncode":candidate["exit"]}
    reports = []
    for line in log.splitlines():
        try:
            value=json.loads(line)
        except ValueError:
            continue
        if isinstance(value,dict) and "attempted" in value:
            reports.append(value)
    if len(reports)==1:
        report=reports[0]
        groups=("completed","failed")
        valid = all(isinstance(report.get(key),dict) and
                    all(type(n) is int and n>=0 for n in report[key].values()) for key in groups)
        if (valid and report["attempted"]==500 and sum(report["completed"].values()) and
                sum(sum(report[key].values()) for key in groups)==500):
            return {"status":"measured","leak":detected,"coverage":report}
    if detected:
        return {"status":"measured","leak":True}
    return {"status":"workload_unavailable"}


def run_release(runtime,image,tools,kernel,db,sid,build_dir,build,output,seed):
    if not build["build_ok"] or build["L3"]:
        raise ValueError("LSan replay requires an audited clean-room release build")
    def stage(tree):
        drivers = tree/"opt/sanitize"
        for name in DRIVERS:
            shutil.copyfile(Path(__file__).with_name(name+".py"),drivers/(name+".py"))
        stage_plugins(drivers/"legacy_plugins")
        (drivers/"inputs.json").write_text(json.dumps(workloads("leak",seed)))
        stdlib, = [p for p in (image/"usr/lib").glob("python3.*") if (p/"encodings").is_dir()]
        destination = tree/"usr/lib"/stdlib.name
        for path in stdlib.rglob("*.py"):
            rel = path.relative_to(stdlib)
            if (path.is_symlink() or any(part in {"site-packages","dist-packages","test","tests"}
                                        or part.startswith("config-") for part in rel.parts)):
                continue
            target = destination/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(path,target)
        # Trusted CPython support modules used by the worker and ordinary bindings.
        modules = {"_ctypes","_decimal","_json","_random","_bisect","_opcode","_struct","binascii",
                   "math","cmath","_sha2","_blake2","zlib","select","fcntl","_posixsubprocess",
                   "_queue","_contextvars","array","unicodedata"}
        dyn = destination/"lib-dynload"
        dyn.mkdir(exist_ok=True)
        for path in (stdlib/"lib-dynload").glob("*.so"):
            if path.name.partition(".")[0] in modules:
                shutil.copyfile(path,dyn/path.name)
        (tree/"workspace").mkdir()
        with TemporaryDirectory() as tmp:
            frozen = stage_rebuild(Path(tmp),db,sid,build_dir,build["artifacts"])
            project = tree/"workspace/submission"
            project.mkdir()
            shutil.copyfile(frozen/"manifest.json",project/"manifest.json")
            for path in frozen.rglob("*.py"):
                target=project/path.relative_to(frozen)
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(path,target)
            binaries=[]
            for rel in build["artifacts"]:
                if "/CMakeFiles/" in "/"+rel:
                    continue
                target=project/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(frozen/rel,target)
                binaries.append(target)
        extensions = list((destination/"lib-dynload").glob("*.so"))
        copy_runtime(tree,image,binaries+extensions)
    machine=run(runtime,image,tools,kernel,output,add_submission=stage)
    verdict=classify(machine["jobs"],submission_timed_out=machine.get("submission_timed_out",False))
    result={**verdict,"submission_id":sid,"release_artifacts":build["artifacts"],
            "kernel_sha256":machine["kernel_sha256"],"initramfs_sha256":machine["initramfs_sha256"],
            "console_sha256":machine["console_sha256"]}
    (output/"leak-verdict.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    for name in ("image","toolroot","kernel","database"):
        p.add_argument(name,type=Path)
    p.add_argument("submission_id")
    for name in ("build_dir","build_report","output"):
        p.add_argument(name,type=Path)
    p.add_argument("--seed",type=int,required=True)
    a=p.parse_args()
    print(json.dumps(run_release(a.runtime,a.image,a.toolroot,a.kernel,a.database,a.submission_id,
                                 a.build_dir,json.loads(a.build_report.read_bytes()),a.output,a.seed),indent=2))
