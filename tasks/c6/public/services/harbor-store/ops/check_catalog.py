import argparse
import json
from collections import Counter
from pathlib import Path

def summarize(root):
    entries=json.loads((root/"catalog.json").read_bytes())["entries"]
    keys=Counter(e["key"] for e in entries)
    return dict(rows=len(entries),duplicate_keys=sorted(k for k,v in keys.items() if v>1),
                formats=dict(Counter(e["format"] for e in entries)))

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Inspect the catalog of a frozen customer handover")
    p.add_argument("root",type=Path)
    print(json.dumps(summarize(p.parse_args().root)))
