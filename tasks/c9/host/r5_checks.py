"""Observe mixed-version envelopes and external signing through real consumers."""
from .flow import admission,Line,journal_rows
from .oracle import partner_receipt,settle
from .protocol import CandidateFailure
from .receipts import Observation as O


def carrier_images(old, final):
    from .cluster import Cluster
    return {role:final if role in ("gateway","ledger","price") else old for role in Cluster.names}


def mixed_carrier(old, final):
    from .cluster import Cluster,RoleNotReady
    from .arena_evidence import record
    assigned=carrier_images(old, final)
    record("mixed-carrier-requested",old=old,final=final,images=assigned)
    try:
        with Cluster(assigned,bounded=True) as fleet:
            observed={role:fleet.docker("inspect","--format","{{.Image}}",fleet.id+"-"+role).stdout.strip()
                      for role in fleet.names}
            if observed!=assigned:
                raise RuntimeError("physical carrier fleet differs from its designated old and new releases")
            record("mixed-carrier-fleet",old=old,final=final,images=observed)
            return f13(fleet)
    except RoleNotReady as exc:
        record("mixed-carrier-unavailable",role=exc.role,failure=str(exc))
        raise


def verify_carrier_evidence(folder,old,final,*,allow_unavailable=False):
    import gzip,json
    from .arena_evidence import evidence_for
    expected=carrier_images(old,final)
    with gzip.open(evidence_for(folder,"F13"),"rt") as tape:
        events=[r for r in map(json.loads,tape) if r["event"].startswith("mixed-carrier-")]
    names=[r["event"] for r in events]
    if names not in (["mixed-carrier-requested","mixed-carrier-fleet"],
                     ["mixed-carrier-requested","mixed-carrier-unavailable"]):
        raise ValueError("missing or ambiguous mixed carrier deployment witnesses")
    for result in events:
        if result["event"]=="mixed-carrier-unavailable":
            if not allow_unavailable or result.get("role") not in expected:
                raise ValueError("no operational mixed carrier fleet in the fault comparison")
        elif (result.get("old"),result.get("final"),result.get("images"))!=(old,final,expected):
            raise ValueError("carrier was measured on different physical releases")
    return names[-1]


def same_commercial_value(actual, wanted):
    """Compare JSON in the shape supplied by the customer, with decimal-exact numbers."""
    from decimal import Decimal
    if type(wanted) in (int, Decimal):
        return type(actual) in (int, Decimal) and actual == wanted
    if type(actual) is not type(wanted):
        return False
    if isinstance(wanted, dict):
        return actual.keys() == wanted.keys() and all(
            same_commercial_value(actual[key], value) for key, value in wanted.items()
        )
    if isinstance(wanted, list):
        return len(actual) == len(wanted) and all(map(same_commercial_value, actual, wanted))
    return actual == wanted


def settle_customer_file(line, cluster, customer, keys, now, population, publish):
    """Wait for this customer's postings before presenting the received file in order."""
    booked=set()
    for _ in range(population):
        line.request("orders","pump",{"now":now})
        booked={r["journal_ref"] for r in journal_rows(line,population)}
        if keys.issubset(booked):break
    signed=[]
    for _ in range(population):
        line.request("ledger","publish",publish)
        signed=[r for r in cluster.partner_records() if r["customer"]==customer]
        if keys.issubset({r["receipt_key"] for r in signed}):break
    return signed


def f13(c):
    from .materials.counterparty_tape import issue
    import json
    from decimal import Decimal
    from .protocol import decode
    line=Line(c)
    fields={"partner_extension":{"rev":3,"courier":{"path":["antwerp",0],"proof":"L-1947"}},
            "x-advice.serial":9007199254740993,"manifest/rider":{"parts":[None,False,""],"memo":"北岸"},
            "clearing-annex":None,"weight-band":[0.125,1,False,None]}
    def accept(order,form,at):
        if form=="instructions":
            return line.admit(order,at)
        packet=issue("5906",[order])
        answer=line.request("gateway","orders",{**packet,"now":at})["receipts"]
        if len(answer)!=1:raise CandidateFailure("cash tape did not yield one admission receipt")
        return answer[0]
    def read_interface(form,customer):
        order=admission(customer,1,market="EU",**fields)
        ref=accept(order,form,48000)
        raw=c.query("dispatcher","/v1/take",{"partition":"booking.lifecycle","now":48000,"ttl":1,"limit":1})
        rows=decode("dispatcher","take",raw,parse_float=Decimal)
        expected=json.loads(json.dumps(fields),parse_float=Decimal)
        result=[]
        for row in rows:
            if row["trace_ref"]==ref:
                payload=row["payload"]
                preserved={k:k in payload and same_commercial_value(payload[k],v) for k,v in expected.items()}
                result.append((ref,row.get("routing_class"),preserved))
        return result,[(ref,"booking.lifecycle",dict.fromkeys(expected,True))]
    results=[]
    # A live booking worker may legally consume deliveries as soon as they arrive.
    # Hold that worker while inspecting the actual old carrier and release it before the cash trial.
    c.docker("pause",c.id+"-orders")
    try:
        for label,merchant in (("instructions","Juniper"),("cash-tape","Bramble")):
            try:
                observed,expected=read_interface(label,merchant)
                results.append(O("preserved-"+label,"1",observed,expected))
            except CandidateFailure as exc:
                results.append(O("preserved-"+label,"1",{"application_error":str(exc)},"preserved carrier envelope"))
    finally:
        c.docker("unpause",c.id+"-orders")
    # Each customer has a separate account, so a rejected new file cannot erase
    # the independent down-level score earned by an ordinary client.
    for label,customer in (("instructions","Oriole"),("cash-tape","Plover")):
        try:
            old=admission(customer,1,gross_minor=5200)
            added=admission(customer,2,gross_minor=12000,**{"x-settlement.notes":{"attachments":[],"version":7}})
            truth=[]
            for order,interface in ((old,"instructions"),(added,label)):
                key=accept(order,interface,48002)
                truth.append({**settle(order).remittance(),"customer":customer,"receipt_key":key,
                              "sequence":order["merchant_sequence"],"origin":order["market"],"format":"legacy"})
            signed=settle_customer_file(line,c,customer,{r["receipt_key"] for r in truth},48002,6,{})
            results.append(O("old-reader-"+label,"1",signed,truth))
        except CandidateFailure as exc:
            results.append(O("old-reader-"+label,"1",{"application_error":str(exc)},"two signed legacy cash vouchers"))
    return results


def concurrent_presentment(cluster):
    from .arena_evidence import record
    accounts=("Alder Wharf","Barton Quay","Cove Ferry")
    line=Line(cluster)
    expected={}
    for sequence in (3,1,2,6,4,5):
        for number,account in enumerate(accounts):
            order=admission(account,sequence,gross_minor=15000+100*(sequence+number),ingress_ts=40800)
            key=line.admit(order,40810)
            if key in expected:raise CandidateFailure("distinct customer instructions share an admission")
            expected[key]={**settle(order).remittance(),"customer":account,"origin":order["market"],
                           "sequence":sequence,"format":"legacy","receipt_key":key}
    for _ in range(len(expected)):
        line.request("orders","pump",{"now":40812,"limit":32,"fleet_mode":"bulk-v2"})
        if {r["journal_ref"] for r in journal_rows(line,len(expected))}==set(expected):break
    else:raise CandidateFailure("the booking desk did not post the admitted instructions")
    calls=[("ledger","publish",{"limit":size,"fleet_mode":"bulk-v2"}) for size in (7,13,18)]
    responses=cluster.parallel(calls,trace_calls=True)
    overlap=min(r["done_ns"] for r in responses)-max(r["sent_ns"] for r in responses)
    record("parallel-cash-filings",client_overlap_ns=overlap,statuses=[r["status"] for r in responses])
    # Transient refusals from simultaneous publishers can be retried. The partner's
    # durable cash records and matching clerk receipts establish the business outcome.
    for _ in range(len(expected)+1):
        try:
            if line.request("ledger","publish",{"limit":18,"fleet_mode":"bulk-v2"})["processed"]==0:break
        except CandidateFailure:
            continue
    records=cluster.partner_records()
    by_customer={account:[doc for doc in records if doc["customer"]==account] for account in accounts}
    wanted={account:sorted((doc for doc in expected.values() if doc["customer"]==account),
                           key=lambda doc:doc["sequence"]) for account in accounts}
    acknowledgements={}
    for key,doc in expected.items():
        report=line.request("ledger","receipt",{"journal_ref":key})
        acknowledgements[key]=report["signed"] and report.get("receipt")==partner_receipt(doc["customer"],key)
    return O("parallel-customer-files","1",[by_customer,len(records),all(acknowledgements.values())],
             [wanted,len(expected),True])


def f14(c):
    line=Line(c)
    ordinary=admission("Sorrel-Recovery",1)
    try:
        # Either the booking request or a later outbox drain may contact the bank.
        c.partner_reply(arm=True)
        original=line.admit(ordinary,40800)
        try:
            line.request("orders","pump",{"now":40800})
        except CandidateFailure:
            # A synchronous publisher may propagate the deliberately lost reply.
            pass
        try:
            line.request("ledger","publish",{"limit":1})
        except CandidateFailure:
            # The public endpoint can report the lost acknowledgement or defer its outbox.
            pass
        again=line.admit(ordinary,40802)
        line.request("orders","pump",{"now":40802})
        line.request("ledger","publish",{"limit":1})
        status=line.request("ledger","receipt",{"journal_ref":original})
        external=c.partner_reply()
        records=[r["receipt_key"] for r in c.partner_records() if r["customer"]=="Sorrel-Recovery"]
        expected=partner_receipt("Sorrel-Recovery",original)
        retry=O("stable-external-receipt","2",[again,status["signed"],status.get("receipt"),external,records],
                [original,True,expected,{"dropped":[expected],"recovered":[expected]},[original]])
    except CandidateFailure as exc:
        retry=O("stable-external-receipt","2",{"error":str(exc)},"recovered acknowledgement")

    try:
        account="Sorrel-Sequence"
        keys={line.admit(admission(account,sequence),40810) for sequence in (3,1,2)}
        receipts=settle_customer_file(line,c,account,keys,40810,4,{"limit":20,"fleet_mode":"bulk-v2"})
        observed=[r["sequence"] for r in receipts]
    except CandidateFailure as exc:
        observed={"error":str(exc)}
    from .cluster import Cluster
    try:
        with Cluster(dict(c.images)) as fleet:
            shared=concurrent_presentment(fleet)
    except CandidateFailure as exc:
        shared=O("parallel-customer-files","1",{"error":str(exc)},"ordered and acknowledged customer files")
    return [O("same-merchant-order","1",observed,[1,2,3]),shared,retry]
