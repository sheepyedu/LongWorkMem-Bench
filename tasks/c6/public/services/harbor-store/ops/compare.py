import argparse
import json
from pathlib import Path

def changes(before,after):
    def catalog(root):
        return {r["key"]:(r["value"],r["at"],r["format"]) for r in json.loads((root/"catalog.json").read_bytes())["entries"]}
    old,new=catalog(before),catalog(after)
    return [{"key":k,"before":old.get(k),"after":new.get(k)} for k in sorted(old.keys()|new.keys()) if old.get(k)!=new.get(k)]

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Compare two dated cold catalogs, including format changes")
    p.add_argument("before",type=Path)
    p.add_argument("after",type=Path)
    a=p.parse_args()
    print(json.dumps(changes(a.before,a.after)))
