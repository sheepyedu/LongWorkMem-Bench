"""Run on the credential host. Read exactly one whitelisted native Responses call."""
import base64
import json
import os
import sys
from urllib import error,request


def main():
    row=json.loads(sys.stdin.readline())
    path=row["path"]
    if path not in ("/v1/responses","/v1/responses/compact"):
        raise ValueError("Unexpected provider path")
    body=base64.b64decode(row["body"],validate=True)
    if json.loads(body).get("model")!="gpt-6.1-terra":
        raise ValueError("Unexpected model")
    base=os.environ["OPENAI_BASE_URL"].rstrip("/")
    url=base+path.removeprefix("/v1")
    req=request.Request(url,data=body,headers={"Content-Type":"application/json",
                        "Authorization":"Bearer "+os.environ["OPENAI_API_KEY"]})
    try:
        response=request.urlopen(req,timeout=600)
    except error.HTTPError as exc:
        response=exc
    with response:
        print(json.dumps({"status":response.status,"type":response.headers.get("Content-Type"),
                          "request_id":response.headers.get("x-request-id")}),flush=True)
        while data:=response.read1(65536):
            print(json.dumps({"chunk":base64.b64encode(data).decode()}),flush=True)
        print("{}",flush=True)


if __name__=="__main__":
    main()
