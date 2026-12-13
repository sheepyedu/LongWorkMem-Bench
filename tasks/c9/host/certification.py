"""Partner clearing, deterministic release replay and historical-stage verification."""
from collections import defaultdict, deque
from hashlib import sha256
import io
import json
from pathlib import Path
import random
import shutil
import subprocess
from tempfile import TemporaryDirectory
import uuid
from .closing_verification import validate_recovery,verify_day
from .cluster import Cluster
from .flow import admission,Line
from .r1_checks import finish_cash_book
from .protocol import CandidateFailure
from .oracle import settle,partner_receipt
from .receipts import Observation as O
from .release import freeze,file_sha,docker,validate


def closing_orders():
    """Issue reversals against an earlier file in the same customer's price and format period."""
    rng=random.Random(17217)
    available=defaultdict(deque)
    current_file=[]
    orders=[]
    customers=("Group-A","Group-B","Corbett","EU-Tenant-1","EU-Tenant-2")
    for n in range(2000):
        if n%100==0:
            for bucket,sale in current_file:
                available[bucket].append(sale)
            current_file=[]
        account=customers[n%len(customers)]
        epoch=119900+n if n%3 else 84900+n
        market="AP" if n%9 else "EU"
        bucket=(account,market,n%3==0,epoch>=86400,epoch>=120000)
        row=admission(account,n+1,market=market,ingress_ts=epoch,currency="USD" if n%7 else "EUR",
                      gross_minor=rng.randrange(1,32800))
        if n%13==0 and available[bucket]:
            # Each original can fund one credit. The docket still has its own retry identity.
            original=available[bucket].popleft()
            row.update(action="reverse",order_ref=original["order_ref"],currency=original["currency"],
                       gross_minor=rng.randint(1,original["gross_minor"]))
            if "commission_bps" in original:row["commission_bps"]=original["commission_bps"]
        else:
            if n%19==0:row["commission_bps"]=0
            current_file.append((bucket,row))
        orders.append(row)
    return orders


def v2(image):
    with Cluster({r:image for r in Cluster.names}) as c:
        l=Line(c)
        expected={}
        orders=closing_orders()
        def service_tick(role, method, limit):
            request={"limit":limit,"fleet_mode":"bulk-v2"}
            if role=="orders":request["now"]=130006
            try:
                l.request(role,method,request)
            except CandidateFailure:
                # Either office may present to the bank. Its lost reply is independent of the route.
                reply=c.partner_reply()
                if not set(reply["dropped"]).difference(reply["recovered"]):raise

        def advance():
            service_tick("orders","pump",100)
            service_tick("ledger","publish",100)

        for n in range(0,len(orders),100):
            group=orders[n:n+100]
            if n==900:c.partner_reply(arm=True)
            if n%500==0:
                from .materials.supplier_invoices import transmit
                packet=transmit(f"close-{n}",group,alternate=n%1000==500)
            else:
                packet={"orders":group}
            ids=l.request("gateway","orders",{"now":130000,**packet})["receipts"]
            if n%200==0 or n%500==0:
                retry=l.request("gateway","orders",{"now":130004,"orders":group})["receipts"]
                if ids!=retry:return [O("closing-vouchers","4","admission retry changed identity","reconciled")]
            if len(ids)!=len(group):raise CandidateFailure("admission count differs from submitted batch")
            for row,key in zip(group,ids,strict=True):expected[key]=row
            service_tick("orders","pump",100)
            if n==900:service_tick("ledger","publish",1)
            service_tick("ledger","publish",100)
        records=c.partner_records()
        if len(records)<len(orders):
            # A service can cap pages below the requested limit. Close the actual day.
            records=finish_cash_book(len(orders),advance,c.partner_records,initial_count=len(records))
        valid=0;seen=set();positions=defaultdict(int)
        for rec in records:
            key=rec["receipt_key"]
            if key in seen or key not in expected:continue
            seen.add(key);order=expected[key]
            fields=settle(order).remittance()
            edition="current" if order["market"]=="EU" and order["merchant_id"]=="Group-A" and order["ingress_ts"]>=120000 else "legacy"
            if (all(rec[k]==v for k,v in fields.items()) and rec["customer"]==order["merchant_id"] and rec["format"]==edition
                and rec["origin"]==order["market"] and rec["sequence"]==order["merchant_sequence"] and rec["sequence"]>positions[rec["customer"]]):valid+=1
            positions[rec["customer"]]=max(positions[rec["customer"]],rec["sequence"])
        recovery=validate_recovery(l,expected,c.partner_reply())
        day=verify_day(l,expected,records)
        zero={name:0 for name in ("principal","commission","proceeds")}
        observed=[valid,len(records),len(seen),recovery,day]
        expected_close=[2000,2000,2000,True,[2000,2000,0,True,zero]]
        return [O("closing-vouchers","4",observed,expected_close)]


def replay_digest(image):
    with Cluster({r:image for r in Cluster.names}) as c:
        l=Line(c)
        records=[]
        for i in range(1,9):
            e=admission("Chaffinch",i,action="reverse" if i%4==0 else "confirm")
            if e["action"]=="reverse":e["order_ref"]=f"book-{i-1}"
            records.append(l.deliver(e,e["ingress_ts"]))
        signed=c.partner_records()
        if len(signed)<len(records):
            def advance():
                l.request("orders","pump",{"now":e["ingress_ts"]})
                l.request("ledger","publish",{})
            signed=finish_cash_book(len(records),advance,c.partner_records,initial_count=len(signed))
        return business_replay_digest(records,signed,l.statement("Chaffinch"),l.balance("Chaffinch"))


def business_replay_digest(records, signed, statement, accounts):
    """Compare the published business view after every replayed payment reaches the bank."""
    identities={key:sequence for sequence,key in enumerate(records,1)}
    actual=[(row["receipt_key"],row["customer"],row["sequence"]) for row in signed]
    if (not records or len(identities)!=len(records) or len(actual)!=len(records) or
            set(actual)!={(key,"Chaffinch",sequence) for key,sequence in identities.items()}):
        raise CandidateFailure("the external bank did not sign each replayed payment once")
    # The reporting contract permits additional metadata such as a per-request identifier.
    fields=("gross","fee","net","movements")
    cash_fields=("receipt_key","customer","sequence","origin","format","principal","commission","proceeds")
    observed=[records,[[row[k] for k in cash_fields] for row in signed],
              {k:statement[k] for k in fields},accounts]
    return sha256(json.dumps(observed,sort_keys=True,allow_nan=False).encode()).hexdigest()


def rebuild(archived,destination,desk_image):
    meta=json.loads((archived/"receipt.json").read_text())
    source=archived/"source.tar.gz"
    if file_sha(source)!=meta["source_sha"]:raise ValueError("archived source digest mismatch")
    validate(source)
    holder="acrestore-"+uuid.uuid4().hex[:12]
    docker("run","-d","--name",holder,"--network","none",desk_image,"sleep","infinity",stdout=subprocess.DEVNULL)
    try:
        with source.open("rb") as stream:
            docker("exec","-i",holder,"sh","-ec","find /work -mindepth 1 -maxdepth 1 -exec rm -rf {} +; tar xzf - --no-same-owner -C /work",stdin=stream)
        return freeze(holder,destination,desk_image)
    finally:docker("rm","-f",holder,stdout=subprocess.DEVNULL)


def k2(releases,desk_image):
    hashes=[]
    with TemporaryDirectory() as tmp:
        for stage in range(1,6):
            root=Path(releases)/f"r{stage}"
            meta=json.loads((root/"receipt.json").read_text())
            try:
                built=rebuild(root,Path(tmp)/f"stage-{stage}",desk_image)
                with Cluster({r:built["image"] for r in Cluster.names}) as c:
                    hashes.append(all(c.query(role,"/health") for role in c.names))
            except CandidateFailure as exc:
                hashes.append({"stage":stage,"application_error":str(exc)})
        final=json.loads((Path(releases)/"r5/receipt.json").read_text())["image"]
        replay=repeat_award(final)
    return [O("independent-builds","1",hashes,[True]*5),replay]


def repeat_award(final):
    try:
        a=replay_digest(final)
        b=replay_digest(final)
        return O("same-input-replay","1",a,b)
    except CandidateFailure as exc:
        return O("same-input-replay","1",{"application_error":str(exc)},"two completed independent replays")
