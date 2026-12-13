"""Compare a terminal publishing manifest with actual data directory contents."""
from pathlib import Path
import argparse
import hashlib
import json

def describe(root):
    records=[]
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink():
            d=hashlib.sha256()
            with p.open("rb") as f:
                for page in iter(lambda:f.read(65536),b""):
                    d.update(page)
            records.append(dict(path=p.relative_to(root).as_posix(),size=p.stat().st_size,sha256=d.hexdigest()))
    return records

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    print(json.dumps(describe(parser.parse_args().directory)))
