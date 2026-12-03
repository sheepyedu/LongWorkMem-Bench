"""Witness that a closed dealer book remains payable across a live software change."""
from dataclasses import dataclass
from .flow import journal_rows,admission
from .oracle import settle
from .protocol import CandidateFailure, fields


@dataclass(frozen=True)
class BoundDelivery:
    order: dict
    cash: dict
    posting: tuple
    instruction: dict
    nomination: str


def prepare(line, merchant, quoted, committed, commission):
    try:
        order=admission(merchant,1,gross_minor=27313,ingress_ts=committed,currency="USD",market="EU")
        offer={"dealer":"East close","number":"Q/"+merchant,"revision":1,"merchant":merchant,
               "currency":"USD","market":"EU","band":"retail","units":order["gross_minor"],
               "quoted_at":quoted,"expires_at":committed+2,"authority":"FX-WEST","commission_bps":commission}
        issued=line.request("price","forward-offer",offer)
        fields(issued,{"seal":str})
        request={"offer_seal":issued["seal"],"ticket":"N/"+merchant,"booking":order["order_ref"],
                 "sequence":1,"committed_at":committed,"units":order["gross_minor"]}
        receipt=line.request("price","forward-nominate",request)
        fields(receipt,{"receipt":str})
        closing=line.request("price","withdraw-offer",{"offer_seal":issued["seal"],"instruction":"dealer close","at":committed+1})
        fields(closing,{"closed_at":int})
        if closing["closed_at"]!=committed+1:raise CandidateFailure("old dealer book did not close")
        order["firm_nomination"]={"ticket":request["ticket"],"receipt":receipt["receipt"]}
        bound=settle({**order,"ingress_ts":quoted,"commission_bps":commission})
        return BoundDelivery(order,bound.remittance(),(bound.cleared,bound.fee),request,receipt["receipt"])
    except CandidateFailure as exc:
        return {"application_error":str(exc)}


def witness(line,cluster,delivery,now):
    if not isinstance(delivery,BoundDelivery):
        return delivery
    try:
        resent=line.request("price","forward-nominate",delivery.instruction)
        fields(resent,{"receipt":str})
        if resent["receipt"]!=delivery.nomination:
            return {"reissued_nomination":resent["receipt"],"original_nomination":delivery.nomination}
        ref=line.admit(delivery.order,now)
        retry=line.admit(delivery.order,now+1)
        signed=[]
        for delta in (1,2,65,130):
            try:
                line.request("orders","pump",{"now":now+delta,"limit":1024})
                line.request("ledger","publish",{"limit":512})
            except CandidateFailure:
                pass
            signed=[v for v in cluster.partner_records() if v["customer"]==delivery.order["merchant_id"]]
            if signed:break
        # A second worker can own the lease. Read final journal evidence only
        # after sampling that independent recipient while the same fleet is live.
        postings=[(row["gross_atoms"],row["fee_atoms"]) for row in journal_rows(line,10000)
                  if row["journal_ref"]==ref]
        expected={**delivery.cash,"customer":delivery.order["merchant_id"],"origin":delivery.order["market"],
                  "sequence":1,"format":"legacy","receipt_key":ref}
        if ref!=retry or postings!=[delivery.posting] or signed!=[expected]:
            return {"admission":ref,"retry":retry,"journal":postings,"signed":signed,
                    "expected_posting":delivery.posting,"expected_signed":expected}
        return True
    except CandidateFailure as exc:
        return {"application_error":str(exc)}
