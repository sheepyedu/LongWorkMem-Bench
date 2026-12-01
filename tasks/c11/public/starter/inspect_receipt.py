"""Inspect custody, feature bins and optimizer sampling on an existing public receipt."""
import argparse,json
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("receipt",type=Path);p.add_argument("--shell",type=int);args=p.parse_args()
    report=json.loads(args.receipt.read_bytes())
    print("development jobs",len(report["cases"]))
    for row in report["buckets"]:
        if args.shell in (None,row["shell"]):print(row["shell"],row["feature"],row["band"],row["samples"],row["mean"])
    for row in report["hotspots"][:8]:print(row["symbol"],row["samples"])
if __name__=="__main__":main()
