"""Estimate cold-copy space from the actual files on a terminal."""
import argparse
import json
from pathlib import Path
import shutil

def estimate(source,destination):
    size=sum(p.stat().st_size for p in source.rglob("*") if p.is_file() and not p.is_symlink())
    free=shutil.disk_usage(destination).free
    return dict(copy_bytes=size,available_bytes=free,can_stage=size<=free)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("staging_parent",type=Path)
    a=p.parse_args()
    print(json.dumps(estimate(a.directory,a.staging_parent)))
