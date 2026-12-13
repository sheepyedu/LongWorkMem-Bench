"""Copy one stable cold backup with byte-level verification before publication."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

def copy(source,destination):
    if destination.exists() or source.resolve()==destination.resolve():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        clone=Path(staging)/"backup"
        shutil.copytree(source,clone)
        for p in source.rglob("*"):
            if p.is_file():
                with p.open("rb") as a,(clone/p.relative_to(source)).open("rb") as b:
                    if hashlib.file_digest(a,"sha256").digest()!=hashlib.file_digest(b,"sha256").digest():
                        raise OSError("copy changed during verification")
        os.rename(clone,destination)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("destination",type=Path)
    a=p.parse_args()
    copy(a.source,a.destination)
