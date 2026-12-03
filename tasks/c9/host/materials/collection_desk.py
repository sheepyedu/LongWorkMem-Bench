"""Exercise bank-day standing instructions using the historical merchant population."""
from collections import defaultdict
from datetime import datetime,timedelta,time,timezone
from zoneinfo import ZoneInfo

UTC=timezone.utc
SERIES="Clearing/receivables"
POOL="Correspondent intraday"


class CollectionDesk:
    def __init__(self):
        self.signed=None
        self.original=None
        self.last_mark=None
        self.first_slip=None

    def operate(self,line,period,idx,first,last,document,receipts):
        receipts=list(receipts)
        owners={r["customer"] for r in receipts}
        if idx==0:
            line.request("ledger","fund",{"pool":POOL,"units":5000})
        if idx in (0,9):
            revision=1 if idx==0 else 2
            zone="Europe/Berlin" if revision==1 else "Asia/Singapore"
            rule={"series":SERIES,"revision":revision,"effective":first,"pool":POOL,"merchants":["*"],
                  "authority":f"TA/{revision+36}","calendar":{"zone":zone,"time":"16:20",
                  "weekdays":[0,1,2,3,4],"notice_seconds":1800}}
            rule["advance"]={"proceeds_basis":"debit-turnover" if revision==1 else "settled-net",
                             "cash_per_unit":25000 if revision==1 else 20000,
                             "retained_cents":5000 if revision==1 else 12000,"unit_cap":900}
            if self.signed:rule["predecessor"]=self.signed["fingerprint"]
            self.signed=line.request("ledger","standing-terms",rule)
        revision=1 if idx<9 else 2
        zone=ZoneInfo("Europe/Berlin" if revision==1 else "Asia/Singapore")
        # A subsequent desk rechecks the initially signed clock after the mandate moves regions.
        if self.original:
            frozen=line.request("ledger","scheduled-warrant",{"ticket":self.original["ticket"]})
            if (frozen["fingerprint"],frozen["due"],frozen["revision"])!=(
                    self.original["fingerprint"],self.original["due"],self.original["revision"]):
                raise ValueError("renewal repriced an old scheduled warrant")
        if self.first_slip is not None:
            query, receipt = self.first_slip
            if line.request("ledger","float-statement",query) != receipt:
                raise ValueError("the early intraday statement changed after later collections")
        opening = line.request("ledger","float-statement",{"pool":POOL})
        if self.last_mark is not None and opening["through"] != self.last_mark:
            raise ValueError("unexplained float movements between trading sessions")
        warrants=[]
        advice_rows=[]
        for i,merchant in enumerate(sorted(owners),1):
            cash=[(r["receipt_key"],r["proceeds"]) for r in receipts if r["customer"]==merchant]
            proceeds=sum(max(0,amount) for _,amount in cash)
            returns=sum(max(0,-amount) for _,amount in cash)
            base=proceeds if revision==1 else proceeds-returns
            eligible=max(0,base-(5000 if revision==1 else 12000))
            authorized=min(900,eligible//(25000 if revision==1 else 20000))
            number=f"{period}/{merchant}/cash-advice"
            application={"number":number,"pool":POOL,"merchant":merchant,"series":SERIES,
                         "document":document,"at":last-1200}
            advice=line.request("ledger","advance-advice",application)
            if (advice["ceiling"]!=authorized or advice["eligible_cents"]!=eligible or advice["revision"]!=revision
                    or line.request("ledger","advance-advice",application)!=advice):
                raise ValueError("the advance unit limit differs from actual closed bank receipts")
            backing=[]
            request={"number":number,"limit":11}
            while True:
                page=line.request("ledger","advance-sources",request)
                backing.extend((r["receipt"],r["proceeds"]) for r in page["entries"])
                if page["next"] is None:break
                if page["next"]==request.get("after"):raise ValueError("advance source bookmark did not move")
                request={**request,"after":page["next"]}
            if sorted(backing)!=sorted(cash):
                raise ValueError("cash advice sources differ from the external recipient's book")
            advice_rows.append(advice)
            parts=(("counter",authorized//3),("closing",authorized-authorized//3))
            for label,qty in parts:
                if qty==0:continue
                at=last-1140+i
                ticket=f"{period}/{merchant}/{label}"
                r=line.request("orders","reserve",{"pool":POOL,"merchant":merchant,"ticket":ticket,"units":qty,
                               "advance_advice":number,"standing":{"series":SERIES,"committed":at}})
                if not r["accepted"]:raise ValueError("cash-backed historical reservation was rejected")
                warrant=line.request("ledger","scheduled-warrant",{"ticket":ticket})
                expected=datetime.fromtimestamp(at+1800,UTC).astimezone(zone)
                date=expected.date()
                while True:
                    local=datetime.combine(date,time(16,20),tzinfo=zone)
                    if date.weekday()<5 and local>=expected:break
                    date+=timedelta(days=1)
                if (int(local.timestamp())!=warrant["due"] or warrant["revision"]!=revision
                        or warrant["advance_advice"]!=number or warrant["drawn_units"]!=qty):
                    raise ValueError("scheduled warrant differs from its bank-day or cash authority")
                warrants.append(warrant)
        draw=line.request("ledger","float-statement",{"pool":POOL,"after":opening["through"]})
        expected=defaultdict(int)
        for row in warrants:expected[row["merchant"]]+=row["units"]
        total=sum(expected.values())
        if (draw["customer_claims"]!=expected or draw["first_difference"] is not None
                or draw["peak_claims"]!=total or draw["lowest_available"]!=5000-total):
            raise ValueError("the float custodian and the signed intraday warrants disagree")
        if self.first_slip is None:
            self.first_slip=({"pool":POOL,"after":opening["through"],"through":draw["through"]},draw)
        if self.original is None:self.original=warrants[0]
        cutoff=max(w["due"] for w in warrants)
        before=line.request("ledger","warrants-due",{"series":SERIES,"at":min(w["due"] for w in warrants)-1})
        if before["items"]:raise ValueError("collection was released before the promised clock")
        job=period+"-collection"
        opened=line.request("ledger","open-collection",{"series":SERIES,"job":job,"cutoff":cutoff})
        if opened["count"]!=len(warrants):raise ValueError("incomplete bank-day collection manifest")
        while True:
            claim=line.request("ledger","lease-collection",{"job":job,"worker":"close-control","at":cutoff,"limit":2})
            if not claim["leases"]:break
            for row in claim["leases"]:
                due={"job":job,"worker":"close-control","at":cutoff,"generation":row["generation"],"ticket":row["ticket"]}
                one=line.request("ledger","deliver-collection",due)
                if one!=line.request("ledger","deliver-collection",due):
                    raise ValueError("repeated collection lost its original signed operation")
        finish=line.request("ledger","close-collection",{"job":job})
        remaining=line.request("ledger","pool",{"pool":POOL})
        if finish["released"]!=sum(w["units"] for w in warrants) or remaining["available"]!=5000 or remaining["reserved"]!=0:
            raise ValueError("bank-day amounts did not return to the funding pool")
        closed=line.request("ledger","float-statement",{"pool":POOL,"after":draw["through"]})
        if (closed["units"]!={"fund":0,"draw":0,"return":total} or closed["first_difference"] is not None
                or closed["closing"]["claims"]!=0 or closed["opening"]!=draw["closing"]):
            raise ValueError("the collected warrants did not close the outstanding float")
        for advice in advice_rows:
            final=line.request("ledger","advance-position",{"number":advice["number"]})
            if (final["original"]!=advice or final["assigned_units"]!=advice["ceiling"]
                    or final["still_outstanding"]!=0 or final["unassigned_units"]!=0):
                raise ValueError("returning funds reopened previously assigned collateral")
        self.last_mark=closed["through"]
        cursor=opening["through"]
        filings=[]
        while True:
            page=line.request("ledger","float-entries",{"pool":POOL,"after":cursor,"through":self.last_mark,"limit":3})
            filings.extend(page["entries"])
            if page["next"] is None:break
            if page["next"]<=cursor:raise ValueError("cashier page did not advance")
            cursor=page["next"]
        expected_draws={w["ticket"]:w["units"] for w in warrants}
        for form in ("draw","return"):
            selected=[(r["ticket"],r["units"]) for r in filings if r["form"]==form]
            if sorted(selected)!=sorted(expected_draws.items()):
                raise ValueError("float filings disagree with the bank's warrants")
        return {"advances":advice_rows,"float":{"opening":opening["through"],"issued":draw["through"],"closed":self.last_mark,
                         "peak":total,"minimum_available":draw["lowest_available"],"filings":len(filings)},"revision":revision,"warrants":warrants,"job":job,"manifest":finish["manifest"],"released":finish["released"]}
