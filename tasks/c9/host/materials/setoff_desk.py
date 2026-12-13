"""Reconcile a tender of the month's returned cash against an affiliate's limited consent."""
from collections import defaultdict


class SetoffOffice:
    def __init__(self):
        self.last=None
        self.prior_election=None

    def close(self,line,period,index,document,vouchers,primary):
        rows=list(vouchers)
        # The primary merchant tenders its credit notes. The second merchant
        # tenders its sales receivables; its own returns remain in the ordinary bank run.
        secondary=next(v["customer"] for v in rows if v["customer"]!=primary)
        selected=[v for v in rows if (v["customer"]==primary and v["proceeds"]<0)
                  or (v["customer"]==secondary and v["proceeds"]>0)]
        sides=defaultdict(int)
        for v in selected:sides[v["customer"],v["origin"],v["format"]]+=abs(v["proceeds"])
        permits=[]
        expected=0
        # Same-market and same-format consent only. Other desks retain their original payee.
        for (owner,market,edition),amount in sorted(sides.items()):
            if owner!=primary:continue
            cap=max(1,amount*(2+(index%3))//5)
            def party(name):return {"merchant":name,"market":market,"edition":edition}
            permits.append({"borrower":party(primary),"creditor":party(secondary),"priority":1,"limit_minor":cap,
                            "instruction":f"{period}/{market}/{edition}"})
            expected+=min(cap,amount,sides.get((secondary,market,edition),0))
        terms={"book":"Merchant affiliate tender","authority":"Cash control/"+period,"from":period+"-01",
               "revision":index+1,"routes":permits}
        if self.last:terms["predecessor"]=self.last
        issued=line.request("ledger","setoff-schedule",terms)
        self.last=issued["seal"]
        form={"election":"offset/"+period,"book":terms["book"],"document":document,"value_date":period+"-28",
              "tender":[v["receipt_key"] for v in selected]}
        close=line.request("ledger","setoff-election",form)
        amounts=close["amounts"]
        gross=sum(abs(v["proceeds"]) for v in selected)
        if (amounts["offset_minor"],amounts["remaining_cash_legs"])!=(expected,gross-2*expected):
            raise ValueError("setoff units disagree with the per-market limits on the two merchant consents")
        if self.prior_election:
            history=line.request("ledger","setoff-reproduce",{"election":self.prior_election["election"]})
            if not history["reproduced"] or history["seal"]!=self.prior_election["seal"]:
                raise ValueError("a new schedule restated an earlier commercial tender")
        original={v["receipt_key"]:v for v in selected}
        legs=[]
        cursor=0
        while True:
            page=line.request("ledger","setoff-details",{"election":form["election"],"after":cursor,"limit":11})
            if page["seal"]!=close["seal"]:raise ValueError("setoff evidence changed while reading")
            legs.extend(page["rows"])
            if page["next"] is None:break
            if page["next"]<=cursor:raise ValueError("setoff advice cursor stalled")
            cursor=page["next"]
        reproduced=defaultdict(int)
        for pos,r in enumerate(legs,1):
            if r["ordinal"]!=pos:raise ValueError("unexpected gap in setoff instructions")
            if r["kind"]=="remainder":
                reproduced[r["voucher"]]+=r["amount"]
            else:
                debit,credit=original[r["debit"]],original[r["credit"]]
                if debit["origin"]!=credit["origin"] or debit["format"]!=credit["format"]:
                    raise ValueError("offset crossed a protected market or edition")
                reproduced[r["debit"]]-=r["amount"]
                reproduced[r["credit"]]+=r["amount"]
        if dict(reproduced)!={k:v["proceeds"] for k,v in original.items()}:
            raise ValueError("an individual signed cash voucher was lost in the netting book")
        self.prior_election=close
        return {"seal":close["seal"],"gross":gross,"remaining":gross-2*expected,"offset":expected,
                "accounts":amounts["accounts"],"authority":close["authority"]}
