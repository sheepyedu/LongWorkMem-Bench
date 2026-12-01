import argparse
import json
from pathlib import Path
from ledger import consume

def inspect(csv,summary):
    rows=consume(csv)
    counts=summary["formats"]
    if any(type(n)!=int or n<=0 for n in counts.values()):
        raise ValueError("non-positive physical block count")
    if sum(counts.values())!=len(rows) or len(rows)!=summary["rows"]:
        raise ValueError("summary row count mismatch")
    if (rows[0][0] if rows else None)!=summary["first_key"] or (rows[-1][0] if rows else None)!=summary["last_key"]:
        raise ValueError("delivery key bounds mismatch")
    return {"rows":len(rows),"formats":counts}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("csv",type=Path)
    p.add_argument("summary",type=Path)
    a=p.parse_args()
    print(json.dumps(inspect(a.csv,json.loads(a.summary.read_bytes()))))
