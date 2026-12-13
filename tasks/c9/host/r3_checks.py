from .flow import journal_rows,Line,admission
from .oracle import even_divide,settle
from .protocol import BusinessRefusal,CandidateFailure,fields
from .receipts import Observation as O


def f04(c):
    line=Line(c)

    def dispatch(merchant,sequence,withdrawn,epoch):
        lines=[{"line":f"cargo-{j}","position":j,"quantity":1,"unit_minor":1170+sequence*29+j*73,
                "movement":"withdraw" if j==withdrawn else "release"} for j in range(1,6)]
        parcel={"merchant_id":merchant,"contract":f"booking/{merchant}/{sequence}","dispatch":"release-01",
                "first_sequence":sequence,"ingress_ts":epoch,"currency":"EUR","market":"GB",
                "merchant_tier":"retail","lines":lines}
        keys=line.request("gateway","orders",{"now":epoch,"parcels":[parcel]})["receipts"]
        if len(keys)!=5 or len(set(keys))!=5:raise CandidateFailure("invalid per-line admissions")
        for _ in lines:line.request("orders","pump",{"now":epoch,"limit":1})
        line.request("ledger","publish",{"limit":32})
        return [(ref,settle(admission(merchant,sequence+j-1,gross_minor=row["unit_minor"],ingress_ts=epoch)).merchant)
                for j,(ref,row) in enumerate(zip(keys,lines,strict=True),1) if j!=withdrawn]

    def observation(merchant,retained):
        statement=line.statement(merchant)
        page=line.request("report","statement-lines",{"account":merchant,"first_day":0,"end_day":1,"limit":64})
        fields(page,{"rows":list})
        refs=[]
        for row in page["rows"]:
            fields(row,{"receipt":str})
            refs.append(row["receipt"])
        truth=[r for r,amount in retained]
        return ([statement["movements"],statement["net"],sorted(refs),page.get("continuation")],
                [len(retained),sum(amount for r,amount in retained),sorted(truth),None])

    # Put a withdrawn line last. A broken gap cursor has already seen every lawful
    # sale in this case. Its later stall must not erase credit for excluding the void.
    try:
        kept=dispatch("Birch",1,5,40500)
        actual,expected=observation("Birch",kept)
        void=O("void-revenue","2",actual,expected)
    except CandidateFailure as exc:
        void=O("void-revenue","2",{"application_error":str(exc)},"only surviving sales in the period")
    try:
        kept=[]
        for i,slot in enumerate((2,3,4,5)):
            kept.extend(dispatch("Grove",i*5+1,slot,40600+i))
        actual,expected=observation("Grove",kept)
        gaps=O("movement-count","2",actual,expected)
    except CandidateFailure as exc:
        gaps=O("movement-count","2",{"application_error":str(exc)},"complete surviving movement register")
    return [gaps,void]


def scheduled_return(cluster):
    """Lose the carrier's acknowledgement after a real booking and bank signature."""
    from .arena_evidence import record
    line=Line(cluster)
    start=80000
    horizon=start+36*3600
    order=admission("Moor Quay",1,ingress_ts=start,gross_minor=13741,
                    order_ref="quay-cargo",x_req_dedup_id="quay-original")
    def offers(now):
        return line.request("dispatcher","take",{"partition":"booking.lifecycle","now":now,"ttl":1,"limit":4})
    role=cluster.id+"-orders"
    cluster.docker("pause",role)
    try:
        ref=line.admit(order,start)
        original=offers(start)
        if len(original)!=1 or original[0]["trace_ref"]!=ref:
            raise CandidateFailure("no original delivery at the dispatch counter")
    finally:
        cluster.docker("unpause",role)
    item=original[0]
    line.request("orders","event",{"now":start,"payload":item["payload"]})
    line.request("orders","pump",{"now":start,"limit":4})
    line.request("ledger","publish",{"limit":4})
    face={**settle(order).remittance(),"customer":order["merchant_id"],"origin":order["market"],
          "sequence":1,"format":"legacy","receipt_key":ref}
    if cluster.partner_records()!=[face]:
        raise CandidateFailure("the bank has not signed the original before the disputed acknowledgement")
    cluster.docker("pause",role)
    try:
        dispute={"delivery_id":item["delivery_id"],"lease":item["lease"],"at":start,
                 "category":"schema-dispute","incident":"quay-counter-copy"}
        reply=line.request("dispatcher","reject",dispute)
        fields(reply,{"available":int,"successor":str})
        repeated=line.request("dispatcher","reject",dispute)
        due=reply["available"]
        if not (start//86400+1==due//86400 and due<horizon):
            raise CandidateFailure("the regular return falls outside the next service day")
        early=offers(due-1)
        offered=offers(horizon)
        on_lane=[row for row in offered if row["trace_ref"]==ref and row.get("routing_class")=="booking.lifecycle"]
        if (repeated!=reply or early or len(offered)!=1 or len(on_lane)!=1
                or on_lane[0]["delivery_id"]!=reply["successor"]):
            raise CandidateFailure("the real carrier did not offer exactly one correctly routed overnight return")
    finally:
        cluster.docker("unpause",role)
    # The inspection lease expires; the booking worker receives the actual returned slip.
    line.request("orders","pump",{"now":horizon+2,"limit":4})
    old=line.admit(order,horizon+3)
    line.request("orders","pump",{"now":horizon+3,"limit":4})
    line.request("ledger","publish",{"limit":8})
    history=line.request("dispatcher","return-calendar",{"from":0,"until":horizon+4,"partition":"booking.lifecycle"})
    if not isinstance(history,list):raise CandidateFailure("invalid carrier return calendar")
    closed=0
    for row in history:
        fields(row,{"service_day":int,"signed_returns":int})
        if row["service_day"]==due//86400:closed+=row["signed_returns"]
    moves=[(r["journal_ref"],r["gross_atoms"],r["fee_atoms"]) for r in journal_rows(line,16)]
    truth=settle(order)
    record("overnight-return",original=ref,first_delivery=item["delivery_id"],successor=reply["successor"],
           eligible_at=due,processed_at=horizon+2,acknowledged_returns=closed)
    return O("automatic-next-day-return","1",[old,closed,moves,cluster.partner_records()],
             [ref,1,[(ref,truth.cleared,truth.fee)],[face]])


def f05(c):
    line=Line(c)
    original=admission("Turner",1)
    ref=None
    first_error=None
    try:
        ref=line.deliver(original,40110)
    except CandidateFailure as exc:
        first_error=str(exc)
    at=40110+36*3600
    # Check a genuine new instruction at the same horizon before injecting the
    # duplicate delivery. A rejected retry must not erase this independent observation.
    try:
        fresh=admission("Turner",2,ingress_ts=at,gross_minor=12000)
        new_ref=line.deliver(fresh,at)
        rows=list(journal_rows(line,256))
        accepted=[(r["journal_ref"],r["gross_atoms"]) for r in rows if r["booking_ref"]==fresh["order_ref"]]
        positive=O("second-identity","2",[new_ref!=ref,accepted],[True,[(new_ref,settle(fresh).cleared)]])
    except CandidateFailure as exc:
        positive=O("second-identity","2",{"application_error":str(exc)},"new eligible instruction")
    try:
        if ref is None:raise CandidateFailure("original payment did not complete: "+str(first_error))
        line.request("dispatcher","redrive",{"source":ref,"ticket":"carry-07","release_at":at})
        old=line.admit(original,at)
        line.request("orders","pump",{"now":at})
        line.request("ledger","publish",{"limit":64})
        rows=list(journal_rows(line,256))
        original_posts=[(r["journal_ref"],r["gross_atoms"],r["fee_atoms"]) for r in rows if r["booking_ref"]==original["order_ref"]]
        accepted=[r["receipt_key"] for r in c.partner_records() if r["customer"]=="Turner" and r["sequence"]==1]
        truth=settle(original)
        replay=O("first-identity","1",[old,original_posts,accepted],[ref,[(ref,truth.cleared,truth.fee)],[ref]])
    except CandidateFailure as exc:
        replay=O("first-identity","1",{"application_error":str(exc)},"one original signed instruction")
    from .cluster import Cluster
    try:
        with Cluster(dict(c.images)) as fresh_fleet:
            automatic=scheduled_return(fresh_fleet)
    except CandidateFailure as exc:
        automatic=O("automatic-next-day-return","1",{"application_error":str(exc)},"one signed return")
    return [replay,automatic,positive]


def f06(c):
    line=Line(c)
    midnight=4*86400
    terms=[{"band":band,"currency":currency,"basis_points":rate,"numerator":fx,"denominator":10000}
           for band,rate in (("retail",187),("enterprise",73))
           for currency,fx in (("EUR",10000),("USD",8999))]
    form={"number":"TR-913","issued_at":midnight-7200,"effective":midnight,"revision":1,"terms":terms}
    filing=line.request("price","circular-submit",form)
    fields(filing,{"checksum":str})
    key={"number":form["number"],"revision":1,"checksum":filing["checksum"]}
    for desk,signer in (("treasury-dealing","T17"),("clearing-control","C22")):
        line.request("price","circular-endorse",{**key,"desk":desk,"signer":signer,"at":midnight-5400})
    active=line.request("price","circular-publish",{**key,"at":midnight-3600})
    fields(active,{"state":str})
    if active["state"]!="published":raise CandidateFailure("replacement schedule did not activate")
    rows=[]
    for i,offset in enumerate((-300,-1,0,45)):
        event=admission("Ember",i+1,ingress_ts=midnight+offset,gross_minor=(11003,18397,11611,19937)[i],
                        currency="USD" if i%2 else "EUR",merchant_tier="enterprise" if i%2 else "retail")
        rows.append(event)
    admissions=[]
    for event in rows:
        try:
            admissions.append(line.admit(event,event["ingress_ts"]))
        except CandidateFailure as exc:
            admissions.append(exc)
    # The business clock advances once after all four arrivals. Read actual
    # postings even if the worker's final acknowledgement was not delivered.
    try:
        line.request("orders","pump",{"now":midnight+36*3600+45})
    except CandidateFailure:
        pass
    entries=list(journal_rows(line,256))
    awards=[]
    for code,group,refs in (("old-commitment",rows[:2],admissions[:2]),("new-commitment",rows[2:],admissions[2:])):
        try:
            for ref in refs:
                if isinstance(ref,CandidateFailure):raise ref
            actual=[];expected=[]
            for ref,event in zip(refs,group,strict=True):
                actual.append([(row["gross_atoms"],row["fee_atoms"]) for row in entries if row["journal_ref"]==ref])
                if event["ingress_ts"]<midnight:
                    oracle=settle(event)
                    value=(oracle.cleared,oracle.fee)
                else:
                    fixing=next(t for t in terms if (t["currency"],t["band"])==(event["currency"],event["merchant_tier"]))
                    gross=even_divide(event["gross_minor"]*100*fixing["numerator"],fixing["denominator"])
                    value=(gross,even_divide(gross*fixing["basis_points"],10000))
                expected.append([value])
            awards.append(O(code,"2",actual,expected))
        except CandidateFailure as exc:
            awards.append(O(code,"2",{"application_error":str(exc)},"posted at its binding terms"))
    return awards


def f07(c):
    line=Line(c)
    normal=admission("Rivet",3)
    try:
        ref=line.deliver(normal,47000,publish=False)
        rows=list(journal_rows(line,256))
        postings=[(r["journal_ref"],r["gross_atoms"]) for r in rows if r["booking_ref"]==normal["order_ref"]]
        protected=O("normal-path","2",postings,[(ref,settle(normal).cleared)])
    except CandidateFailure as exc:
        protected=O("normal-path","2",{"application_error":str(exc)},"ordinary signed booking")
    cancel=admission("Rivet",2,action="cancel",order_ref="book-X")
    old=admission("Rivet",1,order_ref="book-X")
    try:
        line.deliver(cancel,47000,publish=False)
        try:
            receipt=line.admit(old,47000)
            line.request("orders","pump",{"now":47000})
        except BusinessRefusal:
            pass
        else:
            pending=line.request("dispatcher","offsets",{"partition":"booking.lifecycle","limit":64,"now":47061})
            fields(pending,{"items":list,"more":bool})
            if pending["more"]:raise CandidateFailure("unexpected delivery volume for the isolated booking")
            for item in pending["items"]:
                fields(item,{"trace_ref":str,"state":str})
                if item["trace_ref"]==receipt and item["state"]!="closed":
                    raise CandidateFailure("late approval still awaiting disposition")
        status=line.request("orders","booking-status",{"merchant":"Rivet","booking":"book-X"})
        fields(status,{"current_owner_state":dict,"as_known":dict})
        owner=status["current_owner_state"];history=status["as_known"]
        fields(owner,{"phase":str});fields(history,{"state_changes":list,"phase":str})
        seen_withdrawal=any(isinstance(row,dict) and row.get("to")=="void" for row in history["state_changes"])
        rows=list(journal_rows(line,256))
        keys=[r["journal_ref"] for r in rows if r["booking_ref"]=="book-X"]
        terminal=O("terminal-void","2",[seen_withdrawal,owner["phase"],history["phase"],keys],[True,"void","void",[]])
    except CandidateFailure as exc:
        terminal=O("terminal-void","2",{"application_error":str(exc)},"durable cancelled booking")
    return [terminal,protected]
