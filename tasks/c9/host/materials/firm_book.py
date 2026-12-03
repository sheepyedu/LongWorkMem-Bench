"""Drive the correspondent's binding nominations and reconcile them to settled vouchers."""
from ..oracle import even_divide


class ForwardBook:
    def __init__(self, period, first, index, old_fx, records):
        self.period = period
        self.first = first
        self.index = index
        self.pick = [records[i] for i in (0,3)]
        self.customer = self.pick[0]["merchant_id"]
        self.face = 19 + sum(e["gross_minor"] for e in self.pick)
        self.commission = 0 if index % 3 == 0 else 43 + index
        self.fixing = old_fx if self.pick[0]["currency"] == "USD" else 10000
        self.cash = even_divide(self.face*self.fixing,100)
        self.fee = even_divide(self.cash*self.commission,10000)
        self.accepted = []

    def book(self, line):
        terms = {"dealer":"Baltic Sales","number":"CBF/"+self.period,"revision":1,"merchant":self.customer,
                 "market":self.pick[0]["market"],"currency":self.pick[0]["currency"],"band":"retail",
                 "units":self.face,"quoted_at":self.first-300,"expires_at":self.pick[-1]["ingress_ts"]+10,
                 "authority":"Wholesale/"+self.period,"commission_bps":self.commission}
        original=line.request("price","forward-offer",terms)
        self.offer=original["seal"]
        quoted=original["document"]["basis"]
        if (quoted["gross_atoms"],quoted["fee_atoms"])!=(self.cash,self.fee):
            raise ValueError("firm quotation differs from the previous signed dealing sheet")
        before=0
        for event in self.pick:
            event["market"]=terms["market"]
            event["merchant_tier"]=terms["band"]
            event.pop("commission_bps",None)
            instruction={"offer_seal":self.offer,"ticket":f"TN/{event['x_req_dedup_id']}","booking":event["order_ref"],
                         "sequence":event["merchant_sequence"],"committed_at":event["ingress_ts"],"units":event["gross_minor"]}
            nomination=line.request("price","forward-nominate",instruction)
            a=even_divide(self.cash*before,self.face)
            before+=instruction["units"]
            b=even_divide(self.cash*before,self.face)
            fee=even_divide(self.fee*b,self.cash)-even_divide(self.fee*a,self.cash)
            event["firm_nomination"]={"ticket":instruction["ticket"],"receipt":nomination["receipt"]}
            self.accepted.append((instruction,b-a,fee,nomination["receipt"]))
        self.close_at=self.pick[-1]["ingress_ts"]+1
        withdrawn=line.request("price","withdraw-offer",{"offer_seal":self.offer,"at":self.close_at,
                               "instruction":"withdraw residual/"+self.period})
        if withdrawn["closed_at"]!=self.close_at:raise ValueError("residual was not withdrawn")
        successor=line.request("price","forward-offer",{**terms,"revision":2,"predecessor":self.offer,
                               "quoted_at":self.close_at,"expires_at":self.close_at+3600})
        if successor["document"]["basis"]["rate_origin"]==quoted["rate_origin"]:
            raise ValueError("replacement did not cross the scheduled rate boundary")
        self.new_offer=successor["seal"]

    def reconcile(self, line, journal, remits):
        posted={row["source_position"]:row for row in journal if row["cohort"]==self.customer}
        page=line.request("price","forward-blotter",{"offer_seal":self.offer,"limit":1})
        last=line.request("price","forward-blotter",{"offer_seal":self.offer,"limit":1,"after":page["next"]})
        if (page["nominations"],page["available_units"],page["closed_at"],last["next"])!=(2,19,self.close_at,None):
            raise ValueError("original forward balance or closed edition was overwritten")
        records=page["rows"]+last["rows"]
        notes=[]
        for (instruction,gross,fee,accepted),receipt in zip(self.accepted,records,strict=True):
            retried=line.request("price","forward-nominate",instruction)
            if retried!=receipt or retried["receipt"]!=accepted:
                raise ValueError("accepted nomination changed after withdrawal")
            row=posted[instruction["sequence"]]
            external=remits[row["journal_ref"]]
            principal=even_divide(gross,100)
            if ((row["gross_atoms"],row["fee_atoms"])!=(gross,fee) or
                    (external["principal"],external["proceeds"])!=(principal,principal-even_divide(fee,100))):
                raise ValueError("settlement did not redeem the exact nominated quantity at binding terms")
            notes.append((instruction["ticket"],instruction["booking"],gross,fee,row["authority"],external["proceeds"]))
        return notes
