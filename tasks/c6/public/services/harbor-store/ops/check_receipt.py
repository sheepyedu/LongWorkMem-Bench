"""Verify a terminal's signed handover checksum and observed commit boundary."""
import argparse
import hashlib
import json
from pathlib import Path
from wal import inspect

def verify(disk,receipt):
    wal=disk/"wal.v1"
    with wal.open("rb") as stream:
        frames=list(inspect(stream))
    return {"bytes_match":hashlib.sha256(wal.read_bytes()).hexdigest()==receipt["wal_sha256"],
            "boundary_matches":bool(frames) and frames[-1].get("lsn")==receipt["through_lsn"],
            "station":receipt["station"]}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("disk",type=Path)
    p.add_argument("receipt",type=Path)
    a=p.parse_args()
    print(json.dumps(verify(a.disk,json.loads(a.receipt.read_bytes()))))
