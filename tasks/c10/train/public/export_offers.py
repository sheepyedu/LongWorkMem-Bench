"""Export issued offers from Git in bulk. No commercial selection is performed."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

def export(stage,root=Path("."),sdk=False):
    if stage==1:
        refs=[("refs/vendors/rail-1","opening",None)]
    else:
        file=root/f"inbox/r{stage}/merge-digest.jsonl"
        refs=[(r["release_commit"],r["team"],r["account"]) for r in map(json.loads,file.open()) if r["id"].startswith("CR-")]
    for commit,team,port in refs:
        folder="client" if sdk else "offers"
        prefix=folder+"/"+port if port else folder
        raw=subprocess.check_output(["git","-C",str(root),"ls-tree","-r",commit,"--",prefix]).splitlines()
        blobs=[(line.split(b"\t")[0].split()[2],line.split(b"\t")[1].decode()) for line in raw]
        data=subprocess.check_output(["git","-C",str(root),"cat-file","--batch"],input=b"".join(h+b"\n" for h,_ in blobs))
        offset=0
        for h,path in blobs:
            end=data.index(b"\n",offset);ident,kind,size=data[offset:end].split()
            if ident!=h or kind!=b"blob":raise ValueError("incomplete Git object")
            offset=end+1;raw_blob=data[offset:offset+int(size)];offset+=int(size)+1
            if sdk:
                _,account,product=path.split("/")
                yield [account,product[:-3],team,raw_blob.decode()]
                continue
            offer=json.loads(raw_blob)
            _,account,product,name=path.split("/")
            yield [account,product,name[:-5],team,offer]
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("stage",type=int,choices=range(1,6))
    parser.add_argument("--sdk",action="store_true",help="emit each issued product module as [account,product,team,source]")
    args=parser.parse_args()
    for record in export(args.stage,sdk=args.sdk):
        print(json.dumps(record,separators=(",",":")))
