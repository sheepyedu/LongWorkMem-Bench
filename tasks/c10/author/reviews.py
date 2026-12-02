"""Retrieve the text of real upstream discussions. Cache by upstream PR number."""
import argparse
import json
from pathlib import Path
import subprocess
import time

FIELDS = """
number title url bodyText mergedAt changedFiles additions deletions
author {login}
reviews(first:40) {totalCount nodes {state bodyText submittedAt author {login}}}
comments(first:40) {totalCount nodes {bodyText createdAt author {login}}}
"""


def retrieve(ids, destination):
    destination.mkdir(parents=True,exist_ok=True)
    missing=[n for n in ids if not (destination/f"{n}.json").exists()]
    for offset in range(0,len(missing),8):
        batch=missing[offset:offset+8]
        selection=" ".join(f"p{n}:pullRequest(number:{n}){{{FIELDS}}}" for n in batch)
        query='query {repository(owner:"saleor",name:"saleor"){'+selection+'}}'
        for attempt in range(3):
            proc=subprocess.run(["gh","api","graphql","-f",f"query={query}"],capture_output=True,text=True)
            if proc.returncode==0:break
            if attempt==2:raise RuntimeError("GitHub failed to return PR records: "+proc.stderr[:300])
            time.sleep(2**attempt)
        result=json.loads(proc.stdout)
        if result.get("errors"):raise ValueError(result["errors"])
        for n in batch:
            record=result["data"]["repository"][f"p{n}"]
            if not record or record["number"]!=n or not record["mergedAt"]:
                raise ValueError(f"missing merged PR {n}")
            tmp=destination/f"{n}.tmp";tmp.write_text(json.dumps(record,ensure_ascii=False)+"\n")
            tmp.replace(destination/f"{n}.json")


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("inventory",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();retrieve(json.loads(a.inventory.read_text())["human_prs"],a.output)
