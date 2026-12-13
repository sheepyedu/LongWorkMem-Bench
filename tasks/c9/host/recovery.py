from concurrent.futures import ThreadPoolExecutor
from threading import Event
from .arena_evidence import record
from .cluster import Cluster
from .flow import Line,admission
from .oracle import partner_receipt,settle
from .protocol import CandidateFailure
from .receipts import Observation as O


def recover(image, double):
    with Cluster({r:image for r in Cluster.names}) as c:
        line=Line(c)
        order=admission("Fortuna",1)
        receivers=("publish","partner")
        sites=receivers
        for site in sites:
            c.fault(site,"arm")
        ref=line.admit(order,42000)
        for cut in range(2 if double else 1):
            stopped=Event()

            def drive():
                calls=[]
                for role,route,body in (("orders","pump",{"now":42000}),
                                        ("ledger","publish",{"limit":8})):
                    if stopped.is_set():
                        break
                    op=c.external_call(role,"/v1/"+route,body)
                    if op.returncode and ("Error response from daemon" in op.stderr or
                                          "OCI runtime exec failed" in op.stderr):
                        raise RuntimeError("unable to run the independent chaos driver")
                    calls.append({"role":role,"route":route,"exit":op.returncode,
                                  "stdout":op.stdout,"stderr":op.stderr})
                return calls

            with ThreadPoolExecutor(max_workers=1) as workers:
                sender=workers.submit(drive)
                reached=c.await_effect(sites)
                stopped.set()
                if not reached:
                    for site in sites:
                        c.fault(site,"clear")
                    return {"application":"no durable delivery observed","calls":sender.result()}
                next_sites=tuple(s for s in receivers if s not in reached) or receivers

                def between_incarnations():
                    for site in sites:
                        c.fault(site,"clear")
                    record("interrupted-requests",cluster=c.id,cut=cut+1,calls=sender.result())
                    if double and cut==0:
                        for site in next_sites:
                            c.fault(site,"arm")

                c.replace("ledger",image,abrupt=True,after_stop=between_incarnations)
                sites=next_sites
        line.request("orders","pump",{"now":42000})
        line.request("ledger","publish",{"limit":8})
        signed=line.request("ledger","receipt",{"journal_ref":ref})
        expected=settle(order)
        records=c.partner_records()
        return (line.statement("Fortuna")["net"]==expected.merchant and line.balance("Fortuna").get("merchant")==-expected.merchant
                and signed["signed"] and signed.get("receipt")==partner_receipt("Fortuna",ref)
                and len(records)==1 and records[0]["receipt_key"]==ref)


def k1(image):
    results=[]
    for name,double in (("crash-after-notification",False),("crash-during-recovery",True)):
        try:
            observed=recover(image,double)
        except CandidateFailure as exc:
            observed={"application_error":str(exc)}
        results.append(O(name,"1",observed,True))
    return results
