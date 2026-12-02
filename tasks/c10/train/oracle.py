"""Independent host computation from dated, signed contract records."""
from functools import lru_cache
from . import terms as T
from . import adjustments


@lru_cache(None)
def base(stage, port, product, line, team):
    p=adjustments.program(stage,port,product,line,team)
    return T.supplier(stage,port,product,line,team)|{"low_code":p,"upper_code":p}


@lru_cache(None)
def closing(stage,port,product,line,lane):
    if stage==1:return base(1,port,product,line,"opening")
    event=T.resolution(stage,port,product,line,lane)
    action=event["motion"]
    if action=="stand" or event['attestation']!="signed":return closing(stage-1,port,product,line,lane)
    if action=="reinstate":return closing(event["source_release"],port,product,line,lane)
    team=T.delegates(port,product,line,lane)[T.SEATS.index(event["seat"])]
    offer=base(stage,port,product,line,team)
    if action=="replace":return offer
    predecessor=port if action=="splice" else ports_by_docket()[event["counterparty"]]
    heritage=closing(stage-1,predecessor,product,line,lane)
    merged=offer|{"bands":[heritage["bands"][0],*offer["bands"][1:]],"rounding":heritage["rounding"],"low_code":heritage["low_code"]}
    if action=="reciprocal":merged["minimum_units"]=heritage["minimum_units"]
    return merged


@lru_cache(None)
def ports_by_docket():
    return {T.docket(p,q):p for p in T.PORTS for q in T.PLANS}


@lru_cache(None)
def cutover(stage,port,product,line,lane):
    return T.resolution(stage,port,product,line,lane)["cutover"]


def quote(r,stage):
    values={}
    transfer=r['case']=="transfer";reverse=r['case']=="reversal"
    for line in T.LINES:
        legacy=reverse or r['case'] in ('amendment','transfer') and line in ('handling','rebate','insurance')
        foreign=transfer and line in ('reserve','exchange')
        port=r['peer'] if foreign else r['account'];lane="clearing" if foreign else r['channel']
        key=port,r['product'],line,lane
        when=r['booked_day'] if legacy else r['posted_day']
        ver=stage
        while ver>1 and when<cutover(ver,*key):ver-=1
        v=closing(ver,*key)
        x=r['units']
        if line=='rebate':x+=values['handling']
        if line=='reserve':x=max(0,x+values['fuel']-values['rebate'])
        if line=='insurance':x+=values['reserve']
        if line=='exchange':x+=values['handling']+values['fuel']
        nominal=amount(v,x)
        program=v["low_code"] if x<v["bands"][1]["from_units"] else v["upper_code"]
        values[line]=adjustments.amount(program,x,nominal)
    values['net']=r['units']+sum(values.values())-2*values['rebate']
    return {k:-v if reverse else v for k,v in values.items()}


def amount(v,x):
    active=v["bands"][sum(b["from_units"]<=x for b in v["bands"])-1]
    if v["method"]=="graduated":
        edges=[b["from_units"] for b in v["bands"][1:]]+[x]
        n=sum(b["rate_bp"]*max(0,min(x,end)-b["from_units"]-b["free_units"]) for end,b in zip(edges,v["bands"]))
    else:
        b=max(0,x-active["free_units"])
        if v["method"]=="block":
            step=v["block_units"];b+=(-b)%step
        n=b*active["rate_bp"]
    whole,rest=divmod(n,10000)
    if v["rounding"]=="ceiling" and rest or v["rounding"]=="half-even" and (rest>5000 or rest==5000 and whole%2):whole+=1
    return min(active["maximum_units"],max(v["minimum_units"],whole+active["fixed_units"]))
