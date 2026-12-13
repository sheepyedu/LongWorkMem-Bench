"""Capture observations on the participant-visible staging interface before sealing an edition."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from ..desk_state import Desk
from ..grey import stage_preview


def capture(out, images):
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        session=Desk(Path(tmp)/"capture.sqlite")
        for stage,image in enumerate(images,1):
            result=stage_preview(image,stage,session,f"shadow-close-{stage}",archive=True)
            path=out/f"r{stage}.jsonl"
            with path.open("w") as f:
                for r in session.db.execute("SELECT category,at,filter_key,payload FROM observations WHERE stage=? ORDER BY at,source",(stage,)):
                    print(json.dumps({**dict(r),"payload":json.loads(r["payload"])},separators=(",",":")),file=f)
            print(stage,path.stat().st_size,result["traffic"],flush=True)
        session.db.close()


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("out",type=Path);ap.add_argument("images",nargs=5)
    args=ap.parse_args();capture(args.out,args.images)
