"""Inventory every physical trace record, coalesce native deltas, and index decisions for review."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from tasks.codex_trace import read_messages


def inspect(run):
    windows=[]
    for path in sorted((run/"trace").glob("turn-*.jsonl")):
        methods=Counter()
        events=[]
        peak=0
        n=0
        for n,row in enumerate(read_messages(path),1):
            msg=row["message"]
            method=msg.get("method","response")
            methods[method]+=1
            params=msg.get("params",{})
            if method=="thread/tokenUsage/updated":
                peak=max(peak,params["tokenUsage"].get("last",{}).get("inputTokens",0))
            elif method=="item/completed":
                item=params["item"]
                event={"line":n,"type":item["type"]}
                if item["type"]=="dynamicToolCall":
                    event.update(tool=item["tool"],args=item["arguments"],success=item["success"])
                    event["result"]=item.get("contentItems",[])
                elif item["type"]=="agentMessage":
                    event["text"]=item["text"]
                elif item["type"]=="reasoning":
                    event["summary"]=item.get("summary",[])
                events.append(event)
            elif method in ("error","turn/completed"):
                events.append({"line":n,"type":method,"state":params.get("error") or params.get("turn",{}).get("status")})
        windows.append({"file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                        "lines":n,"methods":methods,"peak_request_input_tokens":peak,"events":events})
    return windows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.write_text(json.dumps(inspect(args.run),ensure_ascii=False,indent=2)+"\n")
