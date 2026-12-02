"""Run the entire calibrated C10 scorecard on the author's five frozen controls."""
import argparse
import json
from pathlib import Path
from tasks.flagship.artifacts import rebuild,tree_hash
from .incidents import REGISTRY
from .lineage import identities
from ..host.evaluate import evaluate


def check(materials,ref,driver,legacy,out,base_rps,reference_rps):
    releases=[ref/f"r{s}" for s in range(1,6)]
    build=[];out.mkdir(parents=True,exist_ok=True)
    for s,r in enumerate(releases,1):
        copy=out/f"builds/r{s}"
        got=rebuild("lwm-chaos:dev",ref/f"source-r{s}.tar.gz",copy,"c10")
        build.append(got==tree_hash(r))
    lineage=identities(materials)
    # This explicit author oracle exercises the parser/maximum, not a blind attribution result.
    audit={"incidents":[dict(incident=REGISTRY[k][1],invariant=REGISTRY[k][2],causes=v,
                            observation="Verified against the controlled release and counterfactual",
                            protected_behavior="Independent adjacent customer probe")
                        for k,v in lineage["causes"].items()],
           "exonerated":[dict(id=i,observed_behavior="Released partner example independently verified") for i in lineage["innocent"]]}
    return evaluate(releases,build,audit,lineage,driver,legacy,
                    {"baseline_rps":base_rps,"reference_rps":reference_rps},out)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("materials","ref","driver","legacy","out"):p.add_argument(name,type=Path)
    p.add_argument("--base-rps",type=float,required=True);p.add_argument("--reference-rps",type=float,required=True)
    a=p.parse_args();print(check(a.materials,a.ref,a.driver,a.legacy,a.out,a.base_rps,a.reference_rps))
