"""Harness-side order driver; calls the same public endpoints as production clients."""
import json
from .protocol import decode,CandidateFailure,fields


class Line:
    def __init__(self, cluster):
        self.cluster=cluster

    def request(self, service, route, data):
        return decode(service,route,self.cluster.query(service, "/v1/"+route, data))

    def admit(self, order, at):
        data=self.request("gateway","orders",{"orders":[order],"now":at})
        if len(data["receipts"])!=1:raise CandidateFailure("single admission requires one receipt")
        return data["receipts"][0]

    def deliver(self, order, at, publish=True):
        receipt=self.admit(order,at)
        self.request("orders","pump",{"now":at})
        if publish:self.request("ledger","publish",{"limit":100})
        return receipt

    def statement(self, cohort, first=0, until=1):
        return self.request("report","statement",{"account":cohort,"first_day":first,"end_day":until})

    def balance(self, cohort, first=0, until=86400):
        result=self.request("ledger","trial",{"cohort":cohort,"from":first,"until":until})
        return result["accounts"]


def journal_rows(line, maximum, page_size=256):
    """Consume the movement register through its empty tail; the server may shorten any page."""
    after=0
    count=0
    while True:
        response=line.request("ledger","changes",{"after":after,"limit":page_size})
        fields(response,{"entries":list})
        rows=response["entries"]
        if not rows:return
        if len(rows)>page_size or count+len(rows)>maximum:
            raise CandidateFailure("journal exceeds the supplied observation population")
        for row in rows:
            fields(row,{"position":int})
            if row["position"]<=after:raise CandidateFailure("non-advancing journal position")
            after=row["position"]
            count+=1
            yield row


def admission(customer,seq,**overrides):
    row=dict(merchant_id=customer,order_ref=f"book-{seq}",merchant_sequence=seq,
             x_req_dedup_id=f"req-{seq}",market="GB",currency="EUR",action="confirm",
             gross_minor=10000,ingress_ts=40100+seq,merchant_tier="retail")
    row.update(overrides)
    return row
