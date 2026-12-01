import argparse
import json
from pathlib import Path
from client import Client

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Open an actual deployed inspection client")
    p.add_argument("program",type=Path)
    p.add_argument("directory",type=Path)
    p.add_argument("keys",nargs="+")
    a=p.parse_args()
    with Client(a.program,a.directory) as session:
        for k in a.keys:
            print(json.dumps({"key":k,"reply":session.request("get",key=k)}))
