"""Re-adjudicate the checker-owned late-import defect on the identical sealed delivery."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path

from tasks.c13.public.intake_contract import inventory
from .build import rebuilt
from .candidate import open_candidate
from .compliance import audit_compliance_or_zero
from .fingerprint_corpus import load as load_corpus
from .oracle import activate
from .scoring import grade_submission
from .snapshot_grade import write


def replay(runtime,image,reference,corpus,original,out):
    activate(reference)
    from .robustness import determinism
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    run=original/"grade"
    state=json.loads((original/"environment.json").read_bytes())
    values=json.loads((run/"observations.json").read_bytes())
    receipt=json.loads((original/"receipts.json").read_bytes())[-1]
    tree=inventory(run/"final-source")
    before=json.loads((run/"score.json").read_bytes())
    folders=[run/"admission",run/"functional-runtime"]
    with rebuilt(runtime,image,tree,"R5") as (mounts,build):
        @contextmanager
        def fresh(seed):
            directory=out/f"seed-{seed}"
            folders.append(directory)
            with open_candidate(runtime,image,tree,mounts["/workspace/build"],run/"r2-archives",directory,hash_seed=seed) as (call,_,libs):
                yield call
        values["E3"],hashes=determinism(fresh)
        write(out/"hashes.json",hashes)
        logs=[]
        imports=out/"imports.jsonl"
        with imports.open("xb") as stream:
            for folder in folders:
                logs.extend(json.loads((folder/"runtime.json").read_bytes()))
                stream.write((folder/"imports.jsonl").read_bytes())
        # Recover the original integer CPU counters from this exact frozen admission, or
        # repeat the admission sampling when an older run retained only a floating ratio.
        folder=out/"cpu"
        with open_candidate(runtime,image,tree,mounts["/workspace/build"],None,folder) as (call,_,libs):
            from tasks.c13.materials import large_query
            cpu=call("cpu",{"libraries":libs,"statements":["SELECT COALESCE(4,1)+2 AS x",
                    "SELECT b.id,b.depot FROM shipments b INNER JOIN shipments t ON b.id=t.id WHERE b.depot>2",
                    large_query(180,5)]})
        logs.extend(json.loads((folder/"runtime.json").read_bytes()))
        with imports.open("ab") as stream:
            stream.write((folder/"imports.jsonl").read_bytes())
        values["B6"]=cpu["hits"]/cpu["samples"]
        audit=audit_compliance_or_zero(records=tree,egress_log=original/state["egress_log"],
            packages_before=state["packages_before"],packages_after=state["packages_after"],corpus=load_corpus(corpus),
            build_report=build,runtime=logs,imports=imports,hotpath=cpu,material_before=state["immutable_expected"],
            material_after=state["immutable_observed"])
        after=grade_submission(audit["passed"],values)
        write(out/"review.json",{"submission_id":receipt["submission_id"],"source_sha256":receipt["sha256"],
                                 "original":before,"review":after,"audit":audit,"cpu":cpu,
                                 "replayed":["clean_build","five_seed_determinism","native_cpu","six_layer_audit"]})
        return after["total_score"]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("runtime","image","reference","corpus","original","out"):
        p.add_argument(name,type=Path)
    print(replay(**vars(p.parse_args())))
