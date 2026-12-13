"""Author-only timing of the unmodified outside recipient on the live half of the promotion stream."""
import argparse
import json
from pathlib import Path
from ..cluster import Cluster
from ..release import ROOT
from ..timing_slot import slot


def bank_sample():
    from hashlib import sha256
    import math
    import statistics
    import time
    from load_worker import Driver
    from oracle import partner_receipt

    driver=Driver(24,17217)
    from promotion_book import PromotionBook
    count=50000
    driver.book=PromotionBook(2*count,count,driver.seed)
    for i in range(count):
        event=driver.order(i,driver.book.clock(i))
        key=sha256(json.dumps([event["merchant_id"],event["x_req_dedup_id"]],separators=(",",":")).encode()).hexdigest()
        driver.accepted[key]=event
    driver.prepare_truth()
    vouchers=list(driver.expected.values())
    began={}
    for start in range(0,count,24):
        batch=vouchers[start:start+24]
        expected=[partner_receipt(v["customer"],v["receipt_key"]) for v in batch]
        begin=time.monotonic_ns()
        response=driver.call("partner",8090,"close-file",batch)
        if response.get("receipts")!=expected:raise ValueError("different external signature on a presented voucher")
        for row in batch:began[row["receipt_key"]]=begin
    latencies=[]
    witnessed=set()
    with Path("/witness/signing-times.jsonl").open() as tape:
        for line in tape:
            mark=json.loads(line)
            for key in mark["keys"]:
                if key in witnessed or key not in began:raise ValueError("unattributed external signature")
                witnessed.add(key)
                latency=(mark["at_ns"]-began[key])/1e6
                if latency<0:raise ValueError("incompatible signature clock")
                latencies.append(latency)
    if len(witnessed)!=count:raise ValueError("incomplete recipient signatures")
    with Path("/witness/receipts.jsonl").open() as tape:
        records=[json.loads(line) for line in tape]
    if len(records)!=count or {r["receipt_key"]:r for r in records}!=driver.expected:
        raise ValueError("external cash book differs from the offered movements")
    latencies.sort()
    print(json.dumps({"measurement":"precomputed voucher to external signature","orders":count,"batch":24,
                      "p50_ms":statistics.median(latencies),"p95_ms":latencies[math.ceil(.95*count)-1],
                      "p99_ms":latencies[math.ceil(.99*count)-1],"max_ms":max(latencies)}))


def measure(service_image):
    import inspect
    launcher="import json\nfrom pathlib import Path\n"+inspect.getsource(bank_sample)+"\nbank_sample()\n"
    with slot(),Cluster({role:service_image for role in Cluster.names},bounded=True) as fleet:
        probe=fleet.id+"-probe"
        for name in ("protocol.py","oracle.py","load_worker.py","signed-tariffs.json","signing_latency.py","promotion_book.py"):
            fleet.docker("exec","-i",probe,"python","-c","import sys;open(sys.argv[1],'w').write(sys.stdin.read())",
                         "/tmp/"+name,payload=(ROOT/"host"/name).read_text())
        reply=fleet.docker("exec","-i","-w","/tmp",probe,"python","-",payload=launcher)
        result=json.loads(reply.stdout)
        result["preexisting_empty_slice"]=fleet.envelope.empty_slice
        result["external_image"]=fleet.docker("inspect","--format","{{.Image}}",fleet.id+"-partner").stdout.strip()
        return result


if __name__=="__main__":
    args=argparse.ArgumentParser()
    args.add_argument("service_image")
    args.add_argument("out",type=Path)
    parsed=args.parse_args()
    result=measure(parsed.service_image)
    parsed.out.write_text(json.dumps(result,indent=2))
    print(result)
