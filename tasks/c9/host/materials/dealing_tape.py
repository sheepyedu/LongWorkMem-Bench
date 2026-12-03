"""Publish each historical circular from an observed dealer auction, including withdrawals and late prints."""
from fractions import Fraction


def tape(period,index,at,guide):
    seq=index*10+1
    sources=[("Quayside",guide-4,5),("Flint",guide+index%5,11),
             ("Amber",guide+3,8),("Highwater",guide-2+index%4,7),
             ("Longgate",guide+15,15),("Opening broker",guide-7,9),("Cove",guide+8,8)]
    marks=[]
    for n,(dealer,mid,size) in enumerate(sources):
        precision=10000
        width=1+(n%2)
        observed=at-39+n
        if n==4:width=200
        if n==5:observed=at-3600
        if n==3:
            # This desk quotes the reciprocal pair. Its price band is expressed
            # on a different native grid, not converted with binary floats.
            precision=1000000
            central=round(Fraction(precision*10000,mid))
            base,other="EUR","USD"
        else:
            central=mid
            base,other="USD","EUR"
        marks.append({"dealer":dealer,"base":base,"counter":other,"sequence":seq,"observed_at":observed,
                      "received_at":at-6,"condition":"firm","bid":central-width,"ask":central+width,
                      "scale":precision,"size":size})
    withdrawn={k:v for k,v in marks[-1].items() if k not in ("bid","ask","scale","size")}
    withdrawn.update(sequence=seq+1,observed_at=at-2,received_at=at-1,condition="withdrawn")
    return [withdrawn,*marks]


def close(line,period,index,first,guide):
    at=first-86400-60
    events=tape(period,index,at,guide)
    deposited=line.request("price","dealer-prints",{"bulletins":events})["prints"]
    repeated=line.request("price","dealer-prints",{"bulletins":[{**events[2],"received_at":at}]})["prints"]
    if repeated!=[deposited[2]]:
        raise ValueError("dealer retry changed the original receipt or its arrival time")
    cut={"fixing":"Spur/"+period,"base":"USD","counter":"EUR","known_by":at,"observed_by":at,
         "age_seconds":240,"max_spread_bps":30,"quorum":3,"dealer_cap":8,"price_scale":10000}
    issued=line.request("price","adopt-fixing",cut)
    # Independent finite-population median. Each eligible clip contributes at
    # most eight equal votes. Only the four tradable providers enter this series.
    expanded=[]
    for r in events[1:5]:
        bid,ask=Fraction(r["bid"],r["scale"]),Fraction(r["ask"],r["scale"])
        if r["base"]=="EUR":bid,ask=1/ask,1/bid
        expanded.extend([(bid+ask)/2]*min(8,r["size"]))
    expanded.sort()
    middle=(expanded[(len(expanded)-1)//2]+expanded[len(expanded)//2])/2
    usd=round(10000*middle)
    observed=issued["price"]
    if (observed["unrounded"],observed["numerator"],observed["denominator"],observed["eligible_dealers"])!=(
            [middle.numerator,middle.denominator],usd,10000,4):
        raise ValueError("executed dealer fixing disagrees with the independent voting ledger")
    backfill={**events[2],"sequence":events[2]["sequence"]+1,"observed_at":at-1,"received_at":at+3,
              "bid":guide+90,"ask":guide+92}
    line.request("price","dealer-prints",{"bulletins":[backfill]})
    again=line.request("price","adopt-fixing",cut)
    recovery=line.request("price","reproduce-fixing",{"fixing":cut["fixing"]})
    if again!=issued or not recovery["verified"] or recovery["seal"]!=issued["seal"]:
        raise ValueError("backfill replaced an originally adopted exchange rate")
    rows=[];after=0
    while True:
        detail=line.request("price","fixing-dealers",{"fixing":cut["fixing"],"after":after,"limit":3})
        if detail["seal"]!=issued["seal"]:raise ValueError("market tape changed between pages")
        rows.extend(detail["dealers"])
        if detail["next"] is None:break
        if detail["next"]<=after:raise ValueError("dealer page did not advance")
        after=detail["next"]
    dispositions={r["dealer"]:r["status"] for r in rows}
    if (len(rows)!=7 or dispositions["Longgate"]!="wide" or dispositions["Opening broker"]!="stale"
            or dispositions["Cove"]!="withdrawn"):
        raise ValueError("treasury archive failed to preserve the excluded dealing interests")
    return usd,issued,rows


def write(note,fixing,rows):
    mark=fixing["price"]
    note.write(f"\nMarket fixing {fixing['fixing']} adopted {mark['numerator']}/{mark['denominator']} "
               f"from {mark['eligible_dealers']} independent tradable interests. The tape cut was filing {fixing['through_filing']}.\n\n")
    note.write("| Dealer | Sequence | Condition at cut | Capped clip | Midpoint in EUR per USD |\n|---|---:|---|---:|---|\n")
    for r in rows:
        mid="/".join(map(str,r["midpoint"])) if "midpoint" in r else ""
        note.write(f"| {r['dealer']} | {r['sequence']} | {r['status']} | {r.get('weight','')} | {mid} |\n")
