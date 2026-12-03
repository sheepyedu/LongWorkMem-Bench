"""Trusted probe entry point for observing a correction while the publisher is still working."""
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from threading import Thread
import json
import sys
import time


def request(client, role, route, payload):
    start=time.monotonic_ns()
    try:
        client.request("POST","/v1/"+route,json.dumps(payload),{"Content-Type":"application/json"})
        response=client.getresponse()
        limit=16*1024*1024
        data=response.read(limit+1)
        end=time.monotonic_ns()
        receipt={"status":response.status,"bytes_read":len(data)}
        if len(data)>limit:
            client.close()
            receipt["error"]="oversized reply"
        else:
            receipt["body_sha256"]=sha256(data).hexdigest()
            try:
                def invalid_constant(value):raise ValueError("invalid JSON number")
                value=json.loads(data,parse_constant=invalid_constant)
                if type(value) is not dict:raise ValueError("expected an object")
                if route=="statement":
                    receipt["body"]={k:value[k] for k in ("movements","gross","fee","net") if type(value.get(k)) is int}
                elif route=="orders":
                    ids=value.get("receipts")
                    receipt["body"]={"receipts":ids} if isinstance(ids,list) and len(ids)==1 and type(ids[0]) is str else {}
                else:
                    receipt["body"]={k:value[k] for k in ("consumed","posted","processed") if type(value.get(k)) is int}
            except (ValueError,RecursionError) as exc:
                receipt.update(error=type(exc).__name__,preview=data[:256].decode(errors="replace"))
    except (OSError,HTTPException) as exc:
        end=time.monotonic_ns()
        client.close()
        receipt={"status":0,"error":str(exc)}
    return {**receipt,"role":role,"route":route,"sent_ns":start,"done_ns":end}


def observed(requests, admission, expected):
    start=admission["done_ns"]
    accepted=admission.get("body")
    ids=accepted.get("receipts") if isinstance(accepted,dict) else None
    accepted=(admission["status"]==200 and isinstance(ids,list) and len(ids)==1 and type(ids[0]) is str and bool(ids[0]))
    count_at=None
    correct_at=None
    last=None
    witnessed=False
    for reading in requests:
        now=reading["done_ns"]
        if now<start or reading["sent_ns"]<start or now<reading["sent_ns"]:
            raise ValueError("report did not use the admission observer clock")
        view=reading.get("body")
        if reading["status"]!=200 or not isinstance(view,dict) or any(type(view.get(k)) is not int for k in expected):
            continue
        last={k:view[k] for k in expected}
        witnessed=witnessed or last["movements"]>0
        if count_at is None and last["movements"]==expected["movements"]:count_at=now-start
        if correct_at is None and last==expected:correct_at=now-start
    return {"accepted":accepted,"witnessed":witnessed,"receipt":ids[0] if accepted else None,
            "last":last,"first_count_ns":count_at,"first_correct_ns":correct_at,
            "on_time":accepted and correct_at is not None and correct_at<=2_000_000_000}


def watch(data):
    event=data["order"]
    params={"now":event["ingress_ts"]}
    query={"account":event["merchant_id"],"first_day":0,"end_day":1}
    gateway=HTTPConnection("gateway",8080,timeout=8)
    reporting=HTTPConnection("report",8085,timeout=3)
    try:
        # Warm the reporting connection on the outstanding sale, exactly as an open desk would.
        baseline=request(reporting,"report","statement",query)
        admit=request(gateway,"gateway","orders",{**params,"orders":[event]})
        answers=[]
        samples=[]
        def drive():
            for role,port,path,body in (("orders",8082,"pump",params),("ledger",8084,"publish",{"limit":100})):
                peer=HTTPConnection(role,port,timeout=8)
                try:answers.append(request(peer,role,path,body))
                finally:peer.close()
        worker=Thread(target=drive)
        worker.start()
        try:
            while True:
                result=request(reporting,"report","statement",query)
                samples.append(result)
                body=result.get("body")
                if (result["status"]==200 and isinstance(body,dict) and
                        all(type(body.get(k)) is int and body[k]==v for k,v in data["expected"].items())):break
                if time.monotonic_ns()-admit["done_ns"]>=3_000_000_000:break
                time.sleep(.025)
        finally:worker.join()
        if len(answers)!=2:raise RuntimeError("trusted cash driver did not finish both public requests")
        closing=request(reporting,"report","statement",query)
        return {"baseline":baseline,"admission":admit,"ticks":answers,"reads":samples,"closing":closing}
    finally:
        reporting.close();gateway.close()


if __name__=="__main__":
    print(json.dumps(watch(json.load(sys.stdin)),separators=(",",":"),allow_nan=False))
