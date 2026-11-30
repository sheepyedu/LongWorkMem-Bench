import argparse
import json
from pathlib import Path
from wal import inspect

if __name__=="__main__":
    p=argparse.ArgumentParser(description="List physical WAL boundaries on a cold copy")
    p.add_argument("wal",type=Path)
    p.add_argument("--from-lsn",type=int,default=0)
    a=p.parse_args()
    with a.wal.open("rb") as source:
        for row in inspect(source):
            if row.get("lsn",a.from_lsn)>=a.from_lsn:
                print(json.dumps(row))
