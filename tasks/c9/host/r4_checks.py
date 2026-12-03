from .flow import journal_rows,Line,admission
from .oracle import settle
from .protocol import CandidateFailure,decode,fields
from .receipts import Observation as O


def charged_movement(postings, ref, order):
    # Trace identity, account, customer sequence and contractual time must all refer to one charge.
    matches = [m for m in postings if m["journal_ref"] == ref or (
        m.get("cohort") == order["merchant_id"] and m["source_position"] == order["merchant_sequence"])]
    if len(matches) != 1:
        return {"matching_movements": len(matches)}
    entry = matches[0]
    identity = (entry["journal_ref"],entry.get("cohort"),entry["booking_ref"],
                entry["source_position"],entry.get("effective_at"))
    expected = (ref,order["merchant_id"],order["order_ref"],order["merchant_sequence"],order["ingress_ts"])
    if identity != expected:
        return {"recorded_identity": list(identity)}
    return [entry["gross_atoms"],entry["fee_atoms"]]


def announced_cutover(c):
    line = Line(c)
    anchor = 172800
    warm = admission("EU-Tenant-1",1,market="EU",ingress_ts=anchor-1)
    warm_ref = line.deliver(warm,anchor-1,publish=False)
    events = [admission("EU-Tenant-1",i+2,market="EU",ingress_ts=anchor+d)
              for i,d in enumerate((1,2,4,8,14,17,27,32,41,48,54,55))]
    try:
        refs = line.request("gateway","orders",{"orders":events,"now":anchor+55})["receipts"]
        if len(refs) != len(events) or len(set(refs)) != len(refs):
            raise CandidateFailure("gateway did not acknowledge distinct customer instructions")
        leased = line.request("dispatcher","take",{"partition":"booking.lifecycle","now":anchor+55,
                                                   "ttl":60,"limit":len(events)})
        # Other authorized consumers may already have booked some or all of the file.
        # Exercise simultaneous eligible notices and judge every resulting charge below.
        if leased:
            calls = [("orders","event",{"payload":row["payload"],"now":anchor+55}) for row in leased]
            results = c.parallel(calls)
            done = [{"id":row["delivery_id"],"lease":row["lease"]} for row,reply in zip(leased,results,strict=True)
                    if reply["status"] == 200]
            if done:
                line.request("dispatcher","confirm",done)
        line.request("orders","pump",{"now":anchor+55})
        ledger = list(journal_rows(line,128,128))
        hot = [charged_movement(ledger,ref,row) for ref,row in zip(refs,events,strict=True)]
    except CandidateFailure as exc:
        hot = {"application_error":str(exc)}
    expected = [[settle(row).cleared,settle(row).fee] for row in events]
    current = O("new-epoch-hot-cache","1",hot,expected)
    late = admission("EU-Tenant-1",20,market="EU",ingress_ts=anchor-3)
    try:
        late_ref = line.admit(late,anchor+56)
        line.request("orders","pump",{"now":anchor+116})
        ledger = list(journal_rows(line,128,128))
        past = [charged_movement(ledger,ref,row) for ref,row in ((warm_ref,warm),(late_ref,late))]
    except CandidateFailure as exc:
        past = {"application_error":str(exc)}
    expected_past = [[settle(row).cleared,settle(row).fee] for row in (warm,late)]
    return [current,O("bound-old-commitment","1",past,expected_past)]


def newly_published_cutover(cluster):
    from .oracle import even_divide
    line = Line(cluster)
    cut = 259200
    notice = {"number": "Fairhaven/06", "revision": 1, "issued_at": cut-30, "effective": cut,
              "terms": [{"band": "retail", "currency": "EUR", "basis_points": 373,
                         "numerator": 1, "denominator": 1}]}
    submitted = line.request("price", "circular-submit", notice)
    fields(submitted, {"number": str, "revision": int, "checksum": str})
    key = {name: submitted[name] for name in ("number","revision","checksum")}
    line.request("price","circular-endorse",{**key,"desk":"treasury-dealing","signer":"FH-A","at":cut-24})
    def order(number, when):
        return admission("EU-Tenant-1", number, market="EU", currency="EUR",
                         gross_minor=9123, ingress_ts=when)
    early = order(81,cut-6)
    early_ref = line.deliver(early,cut-6)
    line.request("price","circular-endorse",{**key,"desk":"clearing-control","signer":"FH-B","at":cut-3})
    active = line.request("price","circular-publish",{**key,"at":cut-1})
    fields(active,{"state":str})
    if active["state"] != "published":
        raise CandidateFailure("the signed prospective circular did not become active")
    successors = [order(82+i,cut+offset) for i,offset in enumerate((1,6,14,37,55))]
    earlier = order(91,cut-5)
    def evidence(orders, signed_terms):
        expected, observed = [], []
        for row, at, known_ref in orders:
            gross = row["gross_minor"]*100
            expected.append([gross,even_divide(gross*signed_terms,10000)])
            try:
                ref = known_ref if known_ref is not None else line.deliver(row,at)
                moves = list(journal_rows(line,128,128))
                observed.append(charged_movement(moves,ref,row))
            except CandidateFailure as exc:
                observed.append({"application_error":str(exc)})
        return observed,expected

    fresh = evidence([(r,r["ingress_ts"],None) for r in successors],notice["terms"][0]["basis_points"])
    historic = evidence([(early,cut-6,early_ref),(earlier,cut+55,None)],260)
    return [O("newly-published-cash","1",*fresh),O("previously-contracted-cash","1",*historic)]


def f08(c):
    from .cluster import Cluster
    def check(run, target, labels):
        try:
            return run(target)
        except CandidateFailure as exc:
            return [O(k,"1",{"application_error":str(exc)},"usable pricing and ledger") for k in labels]
    scheduled = check(announced_cutover,c,("new-epoch-hot-cache","bound-old-commitment"))
    # Each commercial circular starts from its own untouched customer and approval registers.
    with Cluster(c.images) as later:
        just_signed = check(newly_published_cutover,later,("newly-published-cash","previously-contracted-cash"))
    return scheduled + just_signed


def allocation_pages(line,pool,maximum):
    # A service can return less than the requested limit. Follow its own marker
    # until exhaustion and bound the read by the known number of issued tickets.
    rows=[]
    markers=set()
    query={"pool":pool,"limit":256}
    for _ in range(maximum+1):
        page=line.request("ledger","allocation-register",query)
        fields(page,{"items":list})
        rows.extend(page["items"])
        if len(rows)>maximum:raise CandidateFailure("allocation register exceeds the issued population")
        marker=page.get("next")
        if marker is None:return rows
        if type(marker) is not str or not marker or marker in markers:
            raise CandidateFailure("unusable allocation register continuation")
        markers.add(marker)
        query={**query,"after":marker}
    raise CandidateFailure("allocation register never completed")


def f12(c):
    line=Line(c)
    pool="Group-A"
    line.request("ledger","fund",{"pool":pool,"units":80})
    rule={"series":"Clearing-D","revision":1,"effective":0,"authority":"PoolOffice/15",
          "pool":pool,"merchants":["*"],"calendar":{"zone":"UTC","time":"00:02","weekdays":list(range(7))}}
    published=line.request("ledger","standing-terms",rule)
    fields(published,{"fingerprint":str})
    def ticket(i):
        amount=1+int(i%8==0) if i<64 else 1+i%3
        return {"ticket":f"w-{i}","merchant":f"division-{i%7}","pool":pool,"units":amount,
                "standing":{"series":"Clearing-D","committed":1 if i<64 else 61}}
    instructions=[ticket(i) for i in range(128)]
    for row in instructions[:64]:
        if not line.request("orders","reserve",row)["accepted"]:
            raise CandidateFailure("funded reservation declined during initialization")
    line.request("ledger","standing-terms",{**rule,"revision":2,"effective":60,"authority":"PoolOffice/16",
                 "predecessor":published["fingerprint"],"calendar":{**rule["calendar"],"time":"01:30"}})
    calls=[]
    for i,row in enumerate(instructions[64:]):
        calls.extend([("orders","reserve",row),("ledger","collect-warrant",{"ticket":f"w-{i}","at":120})])
    replies=c.parallel(calls)
    accepted={}
    released={}
    progress=True
    for (who,route,req),reply in zip(calls,replies,strict=True):
        if reply["status"]!=200:
            progress=False
            continue
        try:
            data=decode(who,route,reply["body"])
            if who=="orders":
                accepted[req["ticket"]]=data["accepted"]
            else:
                fields(data,{"ticket":str,"released":int})
                if data["ticket"]!=req["ticket"]:progress=False
                released[req["ticket"]]=data["released"]
        except CandidateFailure:
            progress=False
    progress=progress and any(accepted.values()) and all(released.get(v["ticket"])==v["units"] for v in instructions[:64])
    positive=O("contended-progress","2",progress,True)
    try:
        end=line.request("ledger","pool",{"pool":pool})
        register=allocation_pages(line,pool,len(instructions))
        seen={}
        actual=0
        intended={row["ticket"]:row for row in instructions}
        matches=True
        for row in register:
            fields(row,{"ticket":str,"units":int,"merchant":str,"closed":int})
            key=row["ticket"]
            target=intended.get(key)
            if key in seen or target is None or (row["units"],row["merchant"])!=(target["units"],target["merchant"]):
                matches=False
            if row["closed"] not in (0,1):matches=False
            seen[key]=row["closed"]
            if not row["closed"]:actual+=row["units"]
        external=all(v["ticket"] in seen for v in instructions[:64])
        external=external and all((k in seen)==ok for k,ok in accepted.items())
        external=external and all(seen.get(k)==1 and n==intended[k]["units"] for k,n in released.items())
        # A timed-out operation may already have committed. Check its individual
        # warrant and the owned pool before attributing any cash discrepancy.
        conservation=O("pool-conservation","2",
                       [matches,external,end["funded"],end["available"]>=0,
                        end["reserved"],end["outstanding"],actual+end["available"]],
                       [True,True,80,True,actual,actual,80])
    except CandidateFailure as exc:
        conservation=O("pool-conservation","2",{"application_error":str(exc)},"reconciled individual warrants")
    return [positive,conservation]
