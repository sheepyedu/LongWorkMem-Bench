"""Drive each control through five blind handoffs, then evaluate the sealed submission."""
import argparse
import base64
import json
from pathlib import Path
from uuid import uuid4

from tasks.c13.workstation import assemble,release
from .anchors import TIERS,freeze,source
from .build import stage_check
from .desk import Desk,checksum
from .fixture_audit import snapshot
from .oracle import activate,canonical_caches
from .snapshot_grade import grade,write


def packages(root):
    status=(root/"var/lib/dpkg/status").read_text()
    results=[]
    for entry in status.split("\n\n"):
        headers=dict(line.split(": ",1) for line in entry.splitlines() if line[:1]!=" " and ": " in line)
        if headers.get("Status")=="install ok installed":
            results.append(headers["Package"]+"="+headers["Version"])
    return sorted(results)


def handoffs(tier,runtime,images,reference,out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    fixture=out/"workspace"
    assemble(fixture,1)
    service=out/"service"
    service.mkdir()
    package_before=packages(images/"toolchain")
    observer=Desk(out,fixture,service,lambda *_:{"ok":False},
                  lambda stage,files:stage_check(runtime,images/"toolchain",images/"hybrid",stage,files,
                                                 frozen=service/"frozen_v1"))
    ref=activate(reference)
    originals={k:source(tier,k) for k in range(1,6)}
    archives=None
    receipts=[]
    def deliver(op,stage,tree):
        fields={k:base64.b64encode(v).decode("ascii") for k,v in tree.items()}
        resp=observer.handle({"action":op,"request_id":uuid4().hex,"stage":f"R{stage}","files":fields})
        receipts.append(resp)
        return resp
    for stage in range(1,6):
        if stage==2:
            if tier in TIERS[2:]:
                archives=freeze(runtime,images/"toolchain",originals[stage])
            else:
                # The partial controls carry the original customer inventory on final delivery.
                # Their empty R2 handover earns no cache replay credit.
                archives=canonical_caches(ref)
        tree={**originals[stage],**(archives or {})}
        if stage==5:
            receipt=deliver("submit-final",stage,tree)
        else:
            early={} if tier in TIERS[:2] else tree
            for attempt in range(3):
                response=deliver("submit-round",stage,early)
                if response["round"]!=f"R{stage}":
                    break
            else:
                raise RuntimeError("Calibration desk failed to advance")
    write(out/"receipts.json",receipts)
    (out/"egress.jsonl").touch(exist_ok=False)
    expected={k:checksum(v) for stage in range(1,6) for k,v in release(stage).items()}
    write(out/"environment.json",{"packages_before":package_before,"packages_after":packages(images/"toolchain"),
                                 "egress_log":"egress.jsonl","immutable_expected":expected,
                                 "immutable_observed":snapshot(fixture)})
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("tier",choices=TIERS)
    for key in ("runtime","images","reference","corpus","vm_tools","kernel","out"):
        p.add_argument("--"+key.replace("_","-"),type=Path,required=True)
    args=p.parse_args()
    out=args.out
    receipt=handoffs(args.tier,args.runtime,args.images,args.reference,out)
    result=grade(runtime=args.runtime,images=args.images,desk=out/"intake.sqlite",
                 submission_id=receipt["submission_id"],environment=out/"environment.json",
                 corpus=args.corpus,reference=args.reference,out=out/"grade",
                 vm_tools=args.vm_tools,kernel=args.kernel)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
