"""Billing's as-of customer, consuming delivered UTC records."""
import argparse
import json
from datetime import datetime
from ledger import consume

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("cutoff")
    a=parser.parse_args()
    cutoff=datetime.fromisoformat(a.cutoff)
    print(json.dumps([key for key,value,at in consume(a.csv) if at<=cutoff]))
