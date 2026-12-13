"""Stdio station tool for a native Claude Code client. Uses only the Python standard library."""

import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen


def serve(endpoint,token,catalog):
    for line in sys.stdin:
        req=json.loads(line)
        if "id" not in req:
            continue
        answer={"id":req["id"],"jsonrpc":"2.0"}
        name=req.get("method")
        if name=="initialize":
            result={"protocolVersion":req["params"]["protocolVersion"],"capabilities":{"tools":{}},
                    "serverInfo":{"name":"station","version":"1"}}
        elif name=="tools/list":
            result={"tools":catalog}
        elif name=="ping":
            result={}
        elif name=="tools/call":
            params=req["params"]
            data=json.dumps([params["name"],params.get("arguments",{})]).encode()
            try:
                with urlopen(Request(endpoint,data=data,headers={"Authorization":token}),timeout=650) as response:
                    result={"content":[{"type":"text","text":response.read().decode()}]}
            except OSError:
                result={"isError":True,"content":[{"type":"text","text":
                    "Station command did not return a receipt. Check twin-cli status and the local journal before retrying."}]}
        else:
            answer["error"]={"code":-32601,"message":"Unknown method"}
            print(json.dumps(answer),flush=True)
            continue
        print(json.dumps(answer|{"result":result}),flush=True)


if __name__=="__main__":
    endpoint,token,catalog=sys.argv[1:]
    serve(endpoint,token,json.loads(Path(catalog).read_bytes()))
