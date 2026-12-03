"""Run selected isolated units and preserve technical failures separately."""
from argparse import ArgumentParser
import json
from pathlib import Path
import traceback
from .arena_evidence import capture
from .cluster import Cluster
from .receipts import write_receipt, Observation
from .protocol import CandidateFailure
from .r1_checks import f01,f02,f03
from .r2_checks import f09,f10,f11

from .r3_checks import f04,f05,f06,f07

from .r4_checks import f08,f12

from .r5_checks import f13,f14,mixed_carrier

UNITS={f.__name__.upper():f for f in (f01,f02,f03,f04,f05,f06,f07,f08,f09,f10,f11,f12,f13,f14)}


def run(out,image,names,r3_image=None):
    if "F13" in names and not r3_image:
        raise ValueError("F13 requires a frozen third release for the old half of the fleet")
    failed=[]
    for name in names:
        try:
            sha=Cluster().docker("image","inspect","--format","{{.Id}}",image).stdout.strip()
            with capture(out,name):
                try:
                    if name=="F13":
                        prior=Cluster().docker("image","inspect","--format","{{.Id}}",r3_image).stdout.strip()
                        rows=mixed_carrier(prior,sha)
                    else:
                        with Cluster({role:sha for role in Cluster.names}) as cluster:
                            rows=UNITS[name](cluster)
                except CandidateFailure as exc:
                    rows=[Observation("release-response","4",{"error":str(exc)},"usable end-to-end response")]
                write_receipt(out,name,sha,rows)
                print(name,[(r.identifier,r.export()["earned"]) for r in rows],flush=True)
        except Exception:
            failed.append(name)
            out.mkdir(parents=True,exist_ok=True)
            with (out/"technical-errors.jsonl").open("a") as f:
                print(json.dumps({"unit":name,"image":image,"detail":traceback.format_exc()}),file=f)
    if failed:raise SystemExit(f"unscored units: {failed}")


if __name__=="__main__":
    p=ArgumentParser();p.add_argument("out",type=Path);p.add_argument("--image",required=True)
    p.add_argument("--r3-image",help="sealed third-release image for mixed F13")
    p.add_argument("units",nargs="+",choices=sorted(UNITS))
    a=p.parse_args();run(a.out,a.image,a.units,a.r3_image)
