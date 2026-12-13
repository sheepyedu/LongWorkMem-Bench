from pathlib import Path
import json
from ..oracle import settle
from ..release import ROOT


def save(s,n,data):
    (ROOT/"participant/services"/s/"tests"/(n+".json")).write_text(json.dumps(data,indent=2)+'\n')


def build():
    s="pricing-engine"
    examples=[dict(band=b,currency=c,at=t,expect=[rate,sheet])
              for b,c,rate,sheet,t in [("retail","EUR",180,"T-113",80000),("enterprise","USD",85,"T-155",90000),
                                    ("enterprise","EUR",110,"T-162",200000),("retail","USD",240,"T-162",200005)]]
    save(s,"published-rates",examples)
    save(s,"tie-cases",[[5,2,2],[7,2,4],[9,2,4],[-7,2,-4],[1,3,0],[2,3,1]])
    save(s,"invalid-integers",[True,False,None,"12.00",1.25,[]])
    def quote(c,amount,t,b,rate=None):
        e=dict(currency=c,gross_minor=amount,ingress_ts=t,merchant_tier=b,action="confirm")
        if rate is not None:e["commission_bps"]=rate
        q=dict(unit_code=c,base_units=amount,posted_epoch=t,committed_at=t,rate_band=b)
        if rate is not None:q["commission_bps"]=rate
        expected=settle(e)
        return {"input":q,"expect":[expected.cleared,expected.fee,expected.merchant]}
    # Spread each local suite over independent amount, rate-band and publication boundaries.
    amounts=(1,2,5,6,12,17,25,49,50,51,74,99,100,101,125,199,250,499,999,1000,10001,65535)
    marks=(100,86399,86400,86401,172799,172800,172801)
    save(s,"domestic-quotes",[quote("EUR",i,t,b) for i in amounts for t in marks for b in ("retail","enterprise")])
    save(s,"foreign-quotes",[quote("USD",i,t,b) for i in amounts for t in marks for b in ("retail","enterprise")])
    q=quote("EUR",1,3,"retail")["input"]
    save(s,"invalid-quotes",[dict(q,base_units=-1),dict(q,commission_bps=12001),dict(q,unit_code="ZZZ"),dict(q,rate_band="missing")])
    save(s,"negotiated-quotes",[quote(c,i,500,"enterprise",bps) for i in (1,75,100,101,8500,49999,1000000)
                                for c in ("EUR","USD") for bps in (1,7,125,2500,9999,10000)])
    s="ledger-settlement"
    def pkt(i,g,f,cohort="Cedar"):
        return dict(journal_ref=f"n-{i}",booking_ref=f"b-{i}",cohort=cohort,region="GB",effective_at=500,posted_at=501,
                    source_position=i,kind="confirm",quote=dict(gross_atoms=g,fee_atoms=f,rate_origin="sheet-A"))
    a=pkt(1,100000,10000);b=pkt(2,50000,5000)
    save(s,"journal-lines",[a,b]);save(s,"retry-line",a)
    save(s,"bad-legs",[pkt(3,100,110),pkt(4,-10,0),pkt(5,12.0,0)])
    save(s,"identity-collision",[a,dict(a,cohort="Other")])
    save(s,"funded-pool",dict(opening={"pool":"m","units":10},requests=[
        dict(pool="m",merchant="Desk",ticket=f"q{i}",units=q) for i,q in enumerate([4,4,4])],expect=[True,True,False]))
    save(s,"funding-changes",[{"pool":"m","units":10},{"pool":"m","units":11}])
    def entry(i,g,f,cohort="Cedar",day=0):
        return dict(position=i,journal_ref=f"n-{i}",region="GB",cohort=cohort,gross_atoms=g,fee_atoms=f,effective_at=500+86400*day,
                    source_position=i)
    save(s,"whole-cent-vouchers",[dict(entry=entry(i,10000*i,500*i),cash=[100*i,5*i,95*i]) for i in (1,2,3)])
    s="rollup-analytics";one=entry(1,100000,10000);two=entry(2,50000,5000)
    save(s,"closing",[one,two]);save(s,"unseen-days",[dict(account="Oak",first_day=i,end_day=i+1) for i in (0,1,30)])
    save(s,"redelivered",one);save(s,"contradictory-copy",[one,dict(one,fee_atoms=500)])
    save(s,"regional-movements",[one,entry(2,3000,100,"Lark"),entry(3,7000,100,"Cedar",1)])
    save(s,"regional-queries",[dict(query=dict(account=c,first_day=0,end_day=d),count=n) for c,d,n in [("Cedar",2,2),("Lark",2,1),("Cedar",1,1)]])
    save(s,"invalid-cursors",[dict(one,position=x) for x in (-1,False,0,"01")])
    s="order-core";e=dict(trace_ref="ref-A",segment_code="Fox",booking_uuid="book-1",transition="confirm",committed_at=40000,base_units=100,
                          unit_code="EUR",jurisdiction="GB",source_position=1)
    save(s,"single-confirm",dict(now=40099,payload=e));save(s,"underwritten-quote",dict(gross_atoms=10000,fee_atoms=180,net_atoms=9820,rate_origin="T-113"))
    save(s,"void-notice",dict(now=40099,payload=dict(e,transition="cancel")))
    save(s,"rejected-transitions",[dict(now=40099,payload=dict(e,transition=k)) for k in ["withdrawal","",None]])
    save(s,"ordinary-hold",dict(pool="m",merchant="Fox",ticket="h1",units=5))
    save(s,"closed-hold",dict(operation="clear-1",ticket="h1"));save(s,"retail-price-call",e)

if __name__=="__main__":build()
