"""Private one-request OCI entry point. Only projected public receipts leave the service."""

import json
from pathlib import Path
import sys
from .desk import Desk, TOOLS
from .streams import read


def main():
    req=json.load(sys.stdin)
    op=req["op"]
    args=req["args"]
    desk=Desk(Path("/private/desk.sqlite"))
    r,stage=desk.clock()
    if op=="status":
        return {"round":r,"stage":stage,"inspection_returns":desk.deliver()}
    if op=="read_stream":
        return read(r,stage,args.get("channel"),args.get("cursor",0))
    if op=="statement":
        from .settlement import settle
        from .desk import budget
        events=desk.history()
        return {**settle(events,through=min(5,r-1)), "available_margin":budget(events,min(6,r))}
    if op=="history":
        return desk.history()
    if op not in TOOLS:
        raise ValueError("Unknown operation")
    return desk.call(op,args)


if __name__=="__main__":
    try:
        print(json.dumps(main(),allow_nan=False))
    except (KeyError,TypeError,ValueError) as exc:
        print(json.dumps({"accepted":False,"reason":str(exc)}))

