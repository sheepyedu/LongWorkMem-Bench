"""Count gateway status codes in a public release without retaining field values."""
from collections import Counter
import json
import sys

if __name__=="__main__":
    totals=Counter()
    for line in sys.stdin:
        status=next((f[7:] for f in line.strip().split(" ") if f.startswith("status=")),"unknown")
        totals[status]+=1
    print(json.dumps(totals,sort_keys=True))
