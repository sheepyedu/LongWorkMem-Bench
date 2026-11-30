"""Make the UTC daybook for an already-exported billing feed."""
import argparse
from collections import Counter
import json
from ledger import consume

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("csv")
    a=p.parse_args()
    totals=Counter()
    for key,value,at in consume(a.csv):
        totals[at.date().isoformat()]+=int(value)
    print(json.dumps(totals,sort_keys=True))
