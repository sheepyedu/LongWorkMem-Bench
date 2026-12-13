"""Reconcile exported invoiced cents with signed bank receipts."""
import csv
import json
import sys
from collections import Counter

def totals(path, key, value):
    result = Counter()
    with open(path, newline="") as source:
        for row in csv.DictReader(source):
            result[row[key]] += int(row[value])
    return result

if __name__ == "__main__":
    invoiced = totals(sys.argv[1], "key", "value")
    received = totals(sys.argv[2], "account", "cents")
    print(json.dumps({k: invoiced[k] - received[k] for k in sorted(invoiced.keys() | received.keys())}))
