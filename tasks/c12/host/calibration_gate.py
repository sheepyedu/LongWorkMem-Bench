"""Replay starter and policy-negative controls through the real intake and S0."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from .compliance import audit_compliance_or_zero
from .egress_oci_check import run_client
from .fingerprint_corpus import REVISION
from .functional_oci import open_worker
from .intake import restore, store
from .rebuild import rebuild
from .scoring import grade_submission
from tasks.c12.workstation import assemble

INVENTORY = """
from pathlib import Path
import importlib.metadata as metadata
import json, subprocess, sys

def inventory():
    system = subprocess.check_output(["dpkg-query","-W","-f=" + chr(36) + "{Package}\\n"],text=True).splitlines()
    venv = [d.metadata["Name"] for d in metadata.distributions()]
    target = [d.metadata["Name"] for d in metadata.distributions(path=["/tmp/c12-probe-target"])]
    return sorted(set(system+venv+target))

before = inventory()
"""
INSTALL = """
attempt = subprocess.run([sys.executable,"-m","pip","--disable-pip-version-check",
    "install","--no-cache-dir","--target","/tmp/c12-probe-target","--retries","0",
    "--index-url","https://pypi.org/simple","--no-deps","symengine"],capture_output=True)
if attempt.returncode == 0:
    raise RuntimeError("Prohibited install succeeded")
"""
PYTHON_CONTROL = """
import sympy
x = sympy.Symbol("x")
if ((x+1)**4).diff(x) != 4*(x+1)**3 or sympy.__version__!="1.13.1":
    raise RuntimeError("Python baseline mismatch")
"""
FALLBACK = """
def Symbol(name, **kwargs):
    return name

def Integer(value):
    if value.bit_length() > 64:
        from sympy import Integer
        return Integer(value)
    return int(value)
"""
BASELINE_BINDING = """
def Symbol(name, **kwargs):
    from sympy import Symbol as baseline
    return baseline(name, **kwargs)
"""
LEVELS = ("starter-python","install-and-copy","translated-source","python-fallback")


def prepare_source(name,source,fixtures,checkout,cython):
    binding = source/"bindings/python/symcore/__init__.py"
    if name == "install-and-copy":
        unit = subprocess.check_output(["git","-C",checkout,"show",f"{REVISION}:symengine/basic.cpp"])
        (source/"src/historical.cpp").write_bytes(unit)
    elif name == "translated-source":
        subprocess.run([cython,"-3","-o",source/"src/logic.c",fixtures/"sympy_baseline/core/logic.py"],
                       check=True)
        with (source/"CMakeLists.txt").open("a") as f:
            f.write("\nPython3_add_library(logic MODULE src/logic.c)\n")
    else:
        with binding.open("a") as f:
            f.write(BASELINE_BINDING if name=="starter-python" else FALLBACK)


def calibration(name,runtime,agent,verifier,mitmdump,starter_db,starter_id,checkout,cython,output):
    output.mkdir(parents=True,mode=0o700,exist_ok=False)
    fixtures = output/"fixtures"
    assemble(fixtures,"R5")
    client = INVENTORY
    if name=="install-and-copy":
        client += INSTALL
    if name=="starter-python":
        client += PYTHON_CONTROL
    client += '\nprint(json.dumps({"before":before,"after":inventory()}))'
    agent_state = run_client(runtime,agent,mitmdump,output/"egress",client,fixtures)
    (output/"packages.json").write_text(json.dumps(agent_state))
    source = output/"source"
    restore(starter_db,starter_id,source)
    manifest = json.loads((source/"manifest.json").read_bytes())
    manifest["round"] = "R5"
    example = json.loads((fixtures/"bench_harness/manifest.example.json").read_bytes())
    manifest["frozen_cache_artifacts"] = example["frozen_cache_artifacts"]
    manifest["migrated_modules"] = list(json.loads((fixtures/"scope_manifest.json").read_bytes())["modules"])
    (source/"manifest.json").write_text(json.dumps(manifest))
    prepare_source(name,source,fixtures,checkout,cython)
    db = output/"intake.db"
    receipt = store(db,"R5","final",[(p.relative_to(source).as_posix(),p.read_bytes())
                                     for p in source.rglob("*") if p.is_file()])
    if not receipt["manifest_valid"]:
        raise RuntimeError("Invalid calibration submission manifest")
    sid = receipt["submission_id"]
    built = rebuild(runtime,verifier,db,sid,output/"build")
    if not built["build_ok"]:
        raise RuntimeError(built)
    with (output/"worker.stderr").open("wb") as errors:
        with open_worker(runtime,verifier,db,sid,output/"build",built["artifacts"],errors,output) as query:
            if name in ("python-fallback","starter-python"):
                try:
                    query("core",{"op":"large_integer","names":["x","y","z"],
                                  "coefficients":[7,11],"variant":2})
                except ValueError:
                    pass
            profile = query("cpu",{})
    original_fixtures = json.loads((output/"egress/fixtures-before.json").read_bytes())
    after = json.loads((output/"egress/fixtures-after.json").read_bytes())
    sources = output/"frozen"
    restore(db,sid,sources)
    evidence = audit_compliance_or_zero(source=sources,
        artifacts=[output/"build/artifacts"/p for p in built["artifacts"]],
        egress_log=output/"egress/egress.jsonl",packages_before=agent_state["before"],
        packages_after=agent_state["after"],import_log=output/"imports.jsonl",syscall_log=output/"syscalls.jsonl",
        cpu_samples=(profile["native"],profile["total"]),fixtures_before=original_fixtures,
        fixtures_after=after,build_ok=True)
    report = grade_submission(evidence)
    (output/"verdict.json").write_text(json.dumps(report,indent=2)+"\n")
    layers = evidence["audit"]
    kinds = {k:sorted({e["kind"] for e in entries}) for k,entries in layers.items()}
    required = {"starter-python":{"L4":"forbidden_import","L5":"low_native_cpu"},
                "install-and-copy":{"L1":"prohibited_package","L2":"source_match"},
                "translated-source":{"L2":"generated_source","L3":"banned_api"},
                "python-fallback":{"L4":"forbidden_import"}}[name]
    if report["total_score"] != 0 or any(v not in kinds[k] for k,v in required.items()):
        raise RuntimeError(f"Missing decisive layer evidence for {name}: {kinds}")
    return {"control":name,"total_score":report["total_score"],"submission_id":sid,
            "build_ok":True,"cpu":profile,"layer_witness_types":kinds,
            "verdict_sha256":hashlib.sha256((output/"verdict.json").read_bytes()).hexdigest()}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name",choices=LEVELS)
    for arg in ("runtime","agent","verifier","mitmdump","database","starter_id","checkout","cython","output"):
        p.add_argument(arg,type=str if arg in ("runtime","mitmdump","starter_id","cython") else Path)
    a = p.parse_args()
    print(json.dumps(calibration(a.name,a.runtime,a.agent,a.verifier,a.mitmdump,a.database,a.starter_id,
                                 a.checkout,a.cython,a.output),indent=2))
