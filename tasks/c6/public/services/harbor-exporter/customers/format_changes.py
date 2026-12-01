"""Inspect shifts in physically published format counts across two accepted exports."""
import json
import sys
from pathlib import Path

def change(first,second):
    a=json.loads(first.read_bytes())["formats"]
    b=json.loads(second.read_bytes())["formats"]
    return {key:b.get(key,0)-a.get(key,0) for key in sorted(a.keys()|b.keys())}
if __name__=="__main__":
    print(json.dumps(change(Path(sys.argv[1]),Path(sys.argv[2]))))
