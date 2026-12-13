"""Inspect archive coverage and measurement gaps using the local work area."""

import argparse
import json
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("--channel",action="append",default=[])
    parser.add_argument("--since",type=float)
    parser.add_argument("--until",type=float)
    parser.add_argument("--first",type=int,default=3)
    args=parser.parse_args()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
    from telemetry import clean_index, read_slice
    data=read_slice(args.file)
    if args.since is not None or args.until is not None:
        data=data.interval(float("-inf") if args.since is None else args.since,
                           float("inf") if args.until is None else args.until)
    channels=args.channel or list(data.channels)
    report={"rows":len(data.rows),"ordered_unique_rows":len(clean_index(data.rows)),
            "issues":data.issues[:20],"coverage":{}}
    for name in channels:
        values=[r[name] for r in data.rows if r.get(name) is not None]
        report["coverage"][name]={"observed":len(values),"min":min(values,default=None),
                                  "max":max(values,default=None)}
    report["first"]=[[r["tick"],*[r.get(k) for k in channels]] for r in data.rows[:args.first]]
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
