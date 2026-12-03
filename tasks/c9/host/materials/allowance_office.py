"""A supplier's independent ledger for testing signed turnover certificates against invoices."""
from collections import Counter,defaultdict
from fractions import Fraction


def integral_at(x,levels):
    # Integral of a step function, expressed as increments to each earlier rate.
    previous=0
    total=0
    for boundary,rate in levels:
        total+=max(0,x-boundary)*(rate-previous)
        previous=rate
    return Fraction(total,10000)


class SupplierDesk:
    def __init__(self):
        self.covers={}
        self.lots={}
        self.volume=Counter()
        self.earned=Counter()
        self.journal=[]
        self.audit_receipts=[]

    def issue(self,line,idx,clock):
        if idx not in (0,6,12):return
        for currency in ("EUR","USD"):
            edition=1+idx//6
            rules=[(0,7+edition),(250000,36+edition),(2500000,83+edition),(15000000,119+edition)]
            programme="SVC-"+currency
            method="last-tranche-first" if (edition+(currency=="USD"))%2 else "proportional"
            previous=self.covers.get(currency)
            form={"programme":programme,"edition":edition,"denomination":currency,
                  "authority":f"AC/{currency}/{edition}","since":clock,"previous":previous[0] if previous else None,
                  "credit_method":method,"tranches":[{"starts":start,"basis_points":rate} for start,rate in rules]}
            receipt=line.request("price","allowance-agreement",form)
            if receipt!=line.request("price","allowance-agreement",form):raise ValueError("replayed allowance cover changed")
            self.covers[currency]=(receipt["signature"],method,rules)

    def truth(self,order):
        currency=order["currency"];owner=order["merchant_id"];lot=order["order_ref"]
        key=currency,owner;ticket=(*key,lot)
        principal=order["gross_minor"];sign=1 if order["action"]=="confirm" else -1
        if sign>0:
            cover,method,levels=self.covers[currency]
            opening=self.volume[key]
            exact=integral_at(opening+principal,levels)-integral_at(opening,levels)
            amount=round(exact)
            if ticket in self.lots:raise ValueError("supplier printed a sale twice")
            self.lots[ticket]=[opening,principal,levels,amount,method,0,0,cover]
        else:
            prior=self.lots[ticket]
            opening,face,levels,issued,method,credited,withdrawn,cover=prior
            used=credited+principal
            if used>face:raise ValueError("supplier credited more than the original invoice")
            if method=="proportional":
                total=round(Fraction(issued*used,face))
            else:
                total=issued-round(integral_at(opening+face-used,levels)-integral_at(opening,levels))
            amount=total-withdrawn
            prior[5:7]=[used,total]
        self.volume[key]+=sign*principal;self.earned[key]+=sign*amount
        return (cover,sign*principal,sign*amount,self.volume[key],self.earned[key])

    def post(self,line,rows):
        requests=[{"programme":"SVC-"+r["currency"],"owner":r["merchant_id"],"lot":r["order_ref"],
                   "operation":r["x_req_dedup_id"],"event":r["ingress_ts"],"denomination":r["currency"],
                   "principal":r["gross_minor"],"kind":"purchase" if r["action"]=="confirm" else "credit"}
                  for r in rows]
        packet={"entries":requests}
        reply=line.request("price","allowance-file",packet)
        if reply!=line.request("price","allowance-file",packet):raise ValueError("allowance file was posted twice")
        for raw,receipt in zip(rows,reply["receipts"],strict=True):
            expected=self.truth(raw)
            actual=tuple(receipt[k] for k in ("signed_terms","principal","allowance","account_turnover","account_allowance"))
            if actual!=expected:raise ValueError("purchase allowance or carried credit differs from supplier book")
            self.journal.append((raw["currency"],raw["merchant_id"],raw["ingress_ts"],receipt))
        return reply["receipts"][-1]["filing"]

    def statement(self,line,period,owner,currency,start,end,cut,tag):
        form={"statement":f"SA/{period}/{currency}/{owner}/{tag}","programme":"SVC-"+currency,
              "owner":owner,"from":start,"until":end+1,"through_filing":cut}
        receipt=line.request("price","allowance-close",form)
        rows=[(at,r) for ccy,merchant,at,r in self.journal if ccy==currency and merchant==owner and r["filing"]<=cut]
        opening=[sum(r[k] for at,r in rows if at<start) for k in ("principal","allowance")]
        expected=[r for at,r in sorted(rows,key=lambda v:(v[0],v[1]["filing"])) if start<=at<=end]
        sums=[sum(r[k] for r in expected) for k in ("principal","allowance")]
        if (receipt["opening"],receipt["movements"],receipt["entries"])!=(opening,sums,len(expected)):
            raise ValueError("supplier allowance statement crossed a signed cutoff")
        got=[];after=0
        while True:
            page=line.request("price","allowance-lines",{"statement":form["statement"],"after":after,"limit":19,"seal":receipt["seal"]})
            if page["seal"]!=receipt["seal"]:raise ValueError("allowance pages mixed editions")
            got.extend(page["entries"])
            if page["next"] is None:break
            if page["next"]<=after:raise ValueError("non-advancing allowance page")
            after=page["next"]
        if got!=expected:raise ValueError("allowance statement leaves do not match the independently tracked accounts")
        return form,receipt

    def settle(self,line,period,idx,first,last,orders):
        self.issue(line,idx,first)
        cut=self.post(line,orders[:-2])
        affected=sorted({(r["merchant_id"],r["currency"]) for r in orders[-2:]})
        early={key:self.statement(line,period,*key,first,last,cut,"issued") for key in affected}
        revised=self.post(line,orders[-2:])
        result=[]
        for key,(original,prior) in early.items():
            later=self.statement(line,period,*key,first,last,revised,"supplement")[1]
            if line.request("price","allowance-close",original)!=prior:raise ValueError("supplement rewrote a filed allowance statement")
            self.audit_receipts.append((original,prior))
            result.append([*key,prior["entries"],later["entries"],prior["closing"][1],later["closing"][1],prior["seal"],later["seal"]])
        if idx in (6,12,17):
            query,receipt=self.audit_receipts[0]
            if line.request("price","allowance-close",query)!=receipt:raise ValueError("new price programme revised a closed historical allowance")
        return result
