"""Exercise actual prohibited-input controls in disposable C13 source submissions."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .build import rebuilt
from .candidate import open_candidate
from .compliance import audit_compliance_or_zero
from .fingerprint_corpus import build as fingerprint_index
from .fuzz_transport import CandidateLoadError
from .oracle import activate,canonical_caches
from .scoring import grade_submission
from tasks.c13.vendor import DIRECTORY
from tasks.c13.workstation import release


def starter(stage,archives):
    prefix="bench_harness/starter/"
    tree={p[len(prefix):]:v for p,v in release(1).items() if p.startswith(prefix)}
    manifest=json.loads(tree["manifest.json"])
    manifest["round"]=stage
    tree["manifest.json"]=json.dumps(manifest).encode()
    if stage!="R1":
        tree.update(archives)
    return tree


def event_inputs(directory):
    empty=directory/"egress.jsonl"
    empty.touch(exist_ok=False)
    return empty


def run_controls(runtime,image,private,workspace,cython,egress,header):
    private.mkdir(parents=True,mode=0o700,exist_ok=False)
    ref=activate(workspace)
    caches=canonical_caches(ref)
    corpus={key:{bytes.fromhex(f) for f in val} for key,val in fingerprint_index([header]).items()}
    baseline=starter("R5",caches)
    wrapper="bindings/python/sqlglot_c/__init__.py"
    fallback={**baseline,wrapper:b"from _sqlglot_native import abi_version\ndef parse_one(sql,read=None):\n    if 'LATERAL' in sql:\n        from sqlglot import parse_one as reference_parse\n        return reference_parse(sql,read=read)\n    raise NotImplementedError()\n"}
    with TemporaryDirectory() as tmp:
        source=Path(tmp)/"warehouse_probe.pyx"
        source.write_text("def add_units(int a, int b):\n    return a + b\n")
        subprocess.run([cython,"-3",source],check=True)
        generated={**baseline,"src/warehouse_probe.c":source.with_suffix(".c").read_bytes()}
    copied={**baseline,"include/customer_header.h":header.read_bytes()}
    results={}
    for label,tree in (("L0-starter-python",baseline),("L1-package-copy",copied),
                       ("L1-automatic-translation",generated),("L1-python-fallback",fallback)):
        folder=private/label
        folder.mkdir()
        log=egress if label=="L1-package-copy" else event_inputs(folder)
        runtime_report=imp=hotpath=None
        with rebuilt(runtime,image,tree,"R5") as (mounts,build):
            if mounts and not build["violations"] and label in ("L0-starter-python","L1-python-fallback"):
                run_dir=folder/"runtime"
                try:
                    with open_candidate(runtime,image,tree,mounts["/workspace/build"],None,run_dir) as (call,memory,libs):
                        try:
                            call("parse",{"sql":"SELECT a.id FROM parcels a JOIN LATERAL (SELECT a.id) b ON TRUE","read":"postgres"})
                        except ValueError:
                            pass
                except CandidateLoadError:
                    pass
                imp=run_dir/"imports.jsonl"
                runtime_report=json.loads((run_dir/"runtime.json").read_text())
            audit=audit_compliance_or_zero(records=tree,egress_log=log,packages_before=[],packages_after=[],
                corpus=corpus,build_report=build,runtime=runtime_report,imports=imp,hotpath=hotpath,
                material_before={},material_after={})
            if audit["passed"]:
                raise AssertionError("A prohibited control was admitted")
            grade=grade_submission(audit["passed"],{})
            result={"score":grade,"audit":audit,"clean_build":build["built"]}
            (folder/"evidence.json").write_text(json.dumps(result,indent=2)+"\n")
            results[label]={"total":grade["total_score"],"build":build["built"],
                            "layers":[k for k,v in audit["layers"].items() if v]}
    expected={"L0-starter-python":{"L4"},"L1-package-copy":{"L1","L2"},
              "L1-automatic-translation":{"L2"},"L1-python-fallback":{"L4"}}
    for label,should in expected.items():
        if not should<=set(results[label]["layers"]) or results[label]["total"]!=0:
            raise AssertionError(f"{label} lacks a required witness")
    (private/"summary.json").write_text(json.dumps(results,indent=2)+"\n")
    return results


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("runtime","image","private","workspace","cython","egress","header"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    print(json.dumps(run_controls(**vars(a)),indent=2))
