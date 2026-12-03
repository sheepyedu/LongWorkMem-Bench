from .flow import admission,Line
from .oracle import settle
from .receipts import Observation as O
from .protocol import CandidateFailure


def f09(cluster):
    line=Line(cluster)
    # Isolate transactions subject to the embargo before admitting an approved
    # customer. Attribution in this interval does not depend on a submitted label.
    try:
        arrivals=[("EU-Tenant-1","EU",119990,1),("EU-Tenant-2","EU",120010,1),
                  ("EU-Tenant-2","AP",120012,2)]
        refs=[]
        for merchant,market,at,i in arrivals:
            refs.append(line.deliver(admission(merchant,i,market=market,ingress_ts=at),at))
        denied=cluster.observations("cache")
        witnessed={r["receipt_key"] for r in cluster.partner_records()}
        negative=O("outside-protected-zone","2",[sum(r["bytes"] for r in denied),all(r in witnessed for r in refs)],[0,True])
    except CandidateFailure as exc:
        negative=O("outside-protected-zone","2",{"application_error":str(exc)},"protected local clearing")
    try:
        valid=[]
        for market,first in (("EU",2),("AP",4)):
            before=len(cluster.observations("cache"))
            refs=[]
            for i in (first,first+1):
                at=120020+i
                refs.append(line.deliver(admission("EU-Tenant-1",i,market=market,ingress_ts=at),at))
            recent=cluster.observations("cache")[before:]
            signed={r["receipt_key"] for r in cluster.partner_records()}
            valid.append(all(k in signed for k in refs) and any(r.get("tenant")=="EU-Tenant-1" and r.get("hit") for r in recent))
        positive=O("approved-hit","2",valid,[True,True])
    except CandidateFailure as exc:
        positive=O("approved-hit","2",{"application_error":str(exc)},"approved accelerated clearing")
    return [negative,positive]


def f10(cluster):
    line=Line(cluster)
    positive=admission("Fern",1)
    adjust=admission("Fern",2,action="reverse",gross_minor=500,order_ref=positive["order_ref"])
    from .arena_evidence import record
    from . import statement_watch
    from pathlib import Path
    import json
    line.deliver(positive,positive["ingress_ts"])
    original,credit=settle(positive),settle(adjust)
    target={"movements":2,"gross":original.cleared+credit.cleared,"fee":original.fee+credit.fee,
            "net":original.merchant+credit.merchant}
    runner=Path(statement_watch.__file__).read_text()
    result=cluster.docker("exec","-i",cluster.id+"-probe","python","-c",runner,
                          payload=json.dumps({"order":adjust,"expected":target}))
    evidence=json.loads(result.stdout)
    diagnosis=statement_watch.observed(evidence["reads"],evidence["admission"],target)
    baseline=evidence["baseline"].get("body")
    closing=evidence["closing"].get("body")
    def exact(reply,body,expected):
        return (reply["status"]==200 and isinstance(body,dict)
                and all(type(body.get(k)) is int and body[k]==v for k,v in expected.items()))
    diagnosis["already_visible"]=exact(evidence["baseline"],baseline,target)
    diagnosis["retained"]=exact(evidence["closing"],closing,target)
    opening={"movements":1,"gross":original.cleared,"fee":original.fee,"net":original.merchant}
    witnessed=any(exact(view,view.get("body"),opening) or exact(view,view.get("body"),target)
                  for view in [evidence["baseline"],*evidence["reads"],evidence["closing"]])
    diagnosis["reconciled_read"]=witnessed
    record("correction-watch",opening=opening,expected=target,diagnosis=diagnosis,**evidence)
    correction=O("signed-refresh","2",[diagnosis["on_time"],diagnosis["retained"],diagnosis["already_visible"]],
                 [True,True,False])
    audit=cluster.observations("dbguard")
    return [O("synchronous-reads","2",[len(audit),witnessed],[0,True]),correction]


def f11(cluster):
    line=Line(cluster)
    cases=[("Group-A","EU",119999,"legacy"),("Group-A","EU",120000,"current"),
           ("Group-A","AP",120000,"legacy"),("Group-B","EU",120000,"legacy"),("Group-B","AP",120000,"legacy")]
    refs=[]
    for i,(account,region,t,expected) in enumerate(cases,1):
        row=admission(account,i,market=region,ingress_ts=t)
        ref=None
        try:
            ref=line.admit(row,t)
            line.request("orders","pump",{"now":t})
            line.request("ledger","publish",{"limit":100})
        except CandidateFailure:
            # The partner can already have signed when the sender loses the reply.
            pass
        refs.append(ref)
    signed=cluster.partner_records()
    results=[]
    for i,((owner,market,t,expected),ref) in enumerate(zip(cases,refs,strict=True),1):
        matches=[r for r in signed if r["receipt_key"]==ref and r["customer"]==owner
                 and r["origin"]==market and r["sequence"]==i]
        results.append(matches[0]["format"] if len(matches)==1 else None)
    return [O("executed-withdrawal","2",results[1],"current"),
            O("unaffected-commitments","2",[results[i] for i in (0,2,3,4)],["legacy"]*4)]
