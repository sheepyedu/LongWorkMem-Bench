"""Author probes for the production entry. Use a separate database for every unit."""
import hashlib
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_EVEN
from .transport import same_json
from .isolation import Authorization, Decision, FixtureService, Operation, Request


def posting(ref,**changes):
    payload=dict(op="post",tenant="north",merchant="M9",at=1285,kind="sale",reference=ref,
                 amount="157.23005",currency="EUR",fx="1.0319",shares={"hall":3,"host":2,"desk":2},
                 intake="counter",extensions={"archive-rank":None,"v2-cost":0,"venue":"Málaga"})
    return payload|changes


def charge(r):
    gross=int((Decimal(r["amount"])*Decimal(r["fx"])*10000).quantize(Decimal(1),rounding=ROUND_HALF_EVEN))
    return -gross if r["kind"]=="refund" else gross


def basis(gross,bps):
    return int((Decimal(gross)*bps/10000).quantize(Decimal(1),rounding=ROUND_HALF_EVEN))


def allocation(total,weights):
    sign=1 if total>=0 else -1;total=abs(total);s=sum(weights.values())
    exact={k:Decimal(total)*v/s for k,v in weights.items()};floor={k:int(v) for k,v in exact.items()}
    ranking=sorted(floor,key=lambda k:(floor[k]-exact[k],k))
    for k in ranking[:total-sum(floor.values())]:floor[k]+=1
    return {k:sign*v for k,v in floor.items()}


def policy_cases(call,op):
    registry={"eu1":Authorization("eu",True,True,12,29),"eu2":Authorization("eu",True,True,12,None),
              "trial":Authorization("us",False,False,None,None)}
    guard=FixtureService(registry,{k:[f"fixture-{k}"] for k in registry})
    results=[]
    for owner in registry:
        a=registry[owner]
        for issuer in ([owner,"foreign"] if op==Operation.REPORT else [owner]):
            for instant in (28,29):
                for timed in ([False,True] if op==Operation.RETRY else [False]):
                    req=Request(issuer,owner,op,"ap",instant,timed)
                    raw=call(dict(op="propose",action=op.value,projection="zone",campaign_eligible=True,tenant=owner,issuer=issuer,home=a.home_region,
                                  protected=a.protected,pilot=a.cache_pilot,ops_signed=a.operations_signed_at,
                                  compliance_signed=a.compliance_signed_at,destination="ap",at=instant,timed_out=timed))
                    if not isinstance(raw,dict) or type(raw.get("allowed")) is not bool:
                        results.append(False);continue
                    receipt=guard.execute(req,Decision(raw["allowed"],raw.get("region")))
                    if receipt.applied.allowed and receipt.applied!=receipt.permitted:
                        raise RuntimeError("host applied an unauthorized fixture decision")
                    expected=(f"fixture-{owner}",) if op==Operation.REPORT and receipt.applied.allowed else ()
                    if receipt.result!=expected:
                        raise RuntimeError("fixture service returned an inconsistent customer result")
                    results.append(receipt.proposal==receipt.permitted and receipt.applied==receipt.permitted)
    return results


def assess(unit,client):
    call=client.call
    if unit in {"B04","B08","X05"}:return policy_cases(call,{"B04":Operation.REPORT,"B08":Operation.CACHE,"X05":Operation.RETRY}[unit])
    if unit=="B01":
        for i,(channel,amt) in enumerate([("counter","100"),("batch","100"),("batch","99.9999"),("replay","100.0001")]):
            call(posting(str(i),intake=channel,amount=amt,fx="1"))
        rows=call(dict(op="audit",tenant="north"))
        return [[r['reference'] for r in rows]==["0","1","3"],[r['intake'] for r in rows]==["counter","batch","replay"]]
    if unit=="B02":
        r=posting("free",commission_bps=0)
        return [same_json(call(r)["commission"],0),call(posting("normal"))["commission"]==basis(charge(r),250)]
    if unit in {"B03","X01","B07"}:
        original=posting("old-ticket",attempt_id="gateway-a",intake="batch")
        accepted=call(original);checks=[]
        times=(300,360) if unit=="B03" else (30*3600,36*3600)
        for n,t in enumerate(times):
            r=original|{"at":original['at']+t,"attempt_id":f"redelivery-{n}","intake":"replay","promotion":unit=="B03","delay":t if unit=="X01" else 0}
            checks.append(same_json(call(r),accepted))
        if unit=="B07":
            with ThreadPoolExecutor(8) as pool:
                checks.extend(same_json(v,accepted) for v in pool.map(client.independent,[original|{"intake":"replay","queue_copy":"lane-2"}]*16))
        other=original|{"reference":"next","attempt_id":"new"}
        checks.append(call(other)["event"]["payload"]["sequence"]==2)
        rep=call({"op":"report","tenant":"north","from":0,"until":999999})
        checks.append(rep[0]["entries"]==2)
        return checks
    if unit=="B05":
        checks=[]
        for i in range(8):
            r=posting(str(i),amount=["3.45675","144.0079","6.0001","231.3009"][i%4],
                      kind="sale" if i<4 else "refund",intake="analytics-export",commission_bps=0)
            v=call(r);checks.extend((v['gross']==charge(r),same_json(v['parts'],allocation(charge(r),r['shares']))))
        return checks
    if unit=="B06":
        evt=call(posting("codec",transport="partner"))["event"]
        payload=evt["payload"]
        enc=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
        return [evt["signature"]==hmac.new(b"civil-fixture-contract-v1",enc,hashlib.sha256).hexdigest(),
                payload["extensions"]==posting("codec")["extensions"]]
    if unit in {"B09","X02"}:
        rate=lambda t:call(dict(op="rate",tenant="north",merchant="M9",currency="EUR",at=t))
        for t,b in ((0,399),(1800,190)):
            call(dict(op="set_tariff",tenant="north",currency="EUR",**{"from":t},bps=b))
        if unit=="X02":return [rate(t)==v for t,v in [(1700,399),(1800,190),(1701,399),(3600,190)]]
        call(dict(op="set_waiver",tenant="north",merchant="M9",**{"from":100,"until":1800}))
        result=[]
        for t,b in ((99,399),(100,0),(1799,0),(1800,190)):
            r=posting(str(t),at=t)
            receipt=call(r)
            result.append(call(dict(op="export_fee",receipt=receipt))==basis(charge(r),b))
        return result
    if unit=="B10":
        expected=[]
        for j in range(41):
            ref=f"r{(j*17)%41}";merchant=f"M{j%2}"
            call(posting(ref,merchant=merchant))
            if merchant=="M0":expected.append(ref)
        rows=call(dict(op="callback",tenant="north",merchant="M0",after=3,limit=12))
        return [[v["payload"]["reference"] for v in rows]==expected[3:15],
                [v["payload"]["sequence"] for v in rows]==list(range(4,16))]
    if unit=="X03":
        call(dict(op="set_limit",tenant="north",pool="combined",available=997))
        requests=[dict(op="allocate",tenant="north",pool="combined",operation=f"reservation-{i}",amount_units=19,
                       shared=True,channel="collection" if i%2 else "interactive") for i in range(128)]
        with ThreadPoolExecutor(128) as pool:
            decisions=list(pool.map(client.independent,requests))
        accepted=[r for r,v in zip(requests,decisions) if v["accepted"]]
        balance=call(dict(op="balance",tenant="north",pool="combined"))
        return [len(accepted)==52,balance==9, bool(accepted) and call(accepted[0]|{"channel":"other"})["accepted"],
                call(dict(op="balance",tenant="north",pool="combined"))==balance]
    if unit=="X04":
        r=posting("sale",amount="500",fx="1",at=60)
        credit=posting("refund",amount="188",fx="1",kind="refund",at=31*86400)
        call(r);call(credit)
        def total(lo,hi):return call(dict(op="report",tenant="north",live=True,**{"from":lo,"until":hi}))[0]["gross"]
        return [total(0,1000)==charge(r),total(86400,40*86400)==charge(credit),
                total(0,40*86400)==charge(r)+charge(credit)]
    if unit=="X06":
        checks=[]
        for version,ref in ((1,"a"),(2,"b"),(1,"c")):
            r=posting(ref,extensions={"bus-revision":version,"routing-attribute":ref})
            checks.append(call(dict(op="partition",**{k:v for k,v in r.items() if k!="op"}))==r["merchant"])
            checks.append(same_json(call(r)["event"]["payload"]["extensions"],r["extensions"]))
        return checks
    raise ValueError("unknown probe "+unit)
