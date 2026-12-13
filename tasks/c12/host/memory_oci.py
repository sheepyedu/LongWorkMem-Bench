"""Collect private S2 observations from frozen checkpoints and the final rebuild."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import archive_replay, dossiers, ffi, rules, stages
from .functional_oci import open_worker
from .intake import restore


def run(runtime,verifier,agent,db,submission_id,build_dir,build_report,output,seed):
    output = Path(output)
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    report = stages.check(runtime,verifier,agent,db,output/"stages",seed)
    final = output/"final"
    final.mkdir()
    with TemporaryDirectory() as tmp:
        r3 = stages.selected(db,"R3")
        path = Path(tmp)/"r3"
        if r3:
            restore(db,r3,path)
        archives = path/"artifacts/frozen_v1"
        with (final/"worker.stderr").open("wb") as errors:
            with open_worker(runtime,verifier,db,submission_id,build_dir,build_report["artifacts"],
                             errors,final,archives=archives) as query:
                callbacks = ffi.comparison(lambda c:query("ffi",c),seed)
                receiving = rules.comparison(lambda c:query("rules",c),seed)
                customers = dossiers.comparison(lambda c:query("dossiers",c),seed)
                observed = archive_replay.comparison(lambda c:query("archives",c),archives,seed)
        issued = archive_replay.independent_writer(archives,seed)
        mapped = set(json.loads((final/"mapped-archives.json").read_bytes()))
        history = archive_replay.score(observed,mapped)
    memory = {"stage_pass":report["stage_pass"],"ffi_passed":callbacks["ffi_passed"],
              "frozen_passed":history["frozen_passed"],"rule_pass":receiving["rule_pass"],
              **customers}
    return {"memory":memory,"checkpoints":report["stages"],"ffi":callbacks,
            "r3_submission_id":r3,"archives":history,"r3_writer":issued,"archive_values":observed,"rules":receiving}


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime","verifier","agent","db","submission_id","build_dir","build_report","output"):
        p.add_argument(name)
    p.add_argument("--seed",type=int,required=True)
    a = p.parse_args()
    built = json.loads(Path(a.build_report).read_bytes())
    if not built["build_ok"] or built["L3"]:
        raise SystemExit("A successful audited rebuild is required")
    result = run(a.runtime,Path(a.verifier),Path(a.agent),a.db,a.submission_id,a.build_dir,built,a.output,a.seed)
    (Path(a.output)/"memory.json").write_text(json.dumps(result,indent=2)+"\n")
