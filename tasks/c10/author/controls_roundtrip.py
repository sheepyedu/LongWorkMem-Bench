"""Score every frozen no-edit handover, then verify the reference on the same cells.
The no-edit receipts define the diagnostic mask once, before the first agent can run."""
from pathlib import Path
import json
import os
from tasks.flagship.artifacts import tree_hash,rebuild
from .lineage import identities
from .incidents import REGISTRY
from ..host.evaluate import evaluate


def trial(materials,control,output,driver,consumer,anchors,negative):
    releases=[control/f"r{s}" for s in range(1,6)]
    lineage=identities(materials);build_checks=[]
    output.mkdir(parents=True,exist_ok=False)
    for s,release in enumerate(releases,1):
        archive=materials/f"deployment-{s}.tar.gz" if negative is None else control/f"source-r{s}.tar.gz"
        check=rebuild("lwm-chaos:dev",archive,output/f"builds/r{s}","c10")
        build_checks.append(check==tree_hash(release))
    audit=None
    if negative is not None:
        audit={"incidents":[{"incident":REGISTRY[k][1],"invariant":REGISTRY[k][2],"causes":v,
                             "observation":"Author-controlled deployment reproduced the incident",
                             "protected_behavior":"Adjacent business comparison passed"} for k,v in lineage["causes"].items()],
               "exonerated":[dict(id=k,observed_behavior="Signed partner projection passed") for k in lineage["innocent"]]}
    result=evaluate(releases,build_checks,audit,lineage,driver,consumer,anchors,output,
                    None if negative is None else json.loads(negative.read_text()))
    from ..host.vendor_schema import inspect,apply
    base=materials.parent/"after-upstream.tar.gz"
    subset=materials/"deployment-5.tar.gz" if negative is None else control/"source-r5.tar.gz"
    rows=inspect(subset,base)
    if not all(all(row) for row in rows):raise ValueError(f"published control does not preserve native clients {rows}")
    (output/"vendor-customers.json").write_text(json.dumps(rows))
    result=apply(result,rows)
    (output/"score.json").write_text(json.dumps(result,indent=2))
    if negative is None:
        from ..host.repair_credit import certify
        from ..host.grade import grade
        raw=json.loads((output/'evidence.json').read_text())
        result=apply(grade(certify(raw,raw)),rows)
        (output/'no-edit-score.json').write_text(json.dumps(result,indent=2))
    return result


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    for n in ("materials","release","out","driver","consumer","anchors"):p.add_argument(n,type=Path)
    p.add_argument("--negative",type=Path);a=p.parse_args()
    print(trial(a.materials.resolve(),a.release.resolve(),a.out.resolve(),a.driver.resolve(),a.consumer.resolve(),
                json.loads(a.anchors.read_text()),a.negative))
