from .boundaries import Period,business_key
from .measures import Measures,accumulated


def daily(db,account,period):
    values={r["day"]:Measures.read(r) for r in db.execute(
        "SELECT day,gross,fees,movements FROM daily WHERE cohort=? AND day>=? AND day<? ORDER BY day",
        business_key(account,period))}
    return [(d,values.get(d,Measures())) for d in period.days()]


def band(db,account,period):
    result=db.execute("SELECT coalesce(sum(gross),0) gross,coalesce(sum(fees),0) fees,"
                      "coalesce(sum(movements),0) movements FROM daily WHERE cohort=? AND day>=? AND day<?",
                      business_key(account,period)).fetchone()
    return Measures.read(result)


def closing(db,request):
    span=Period.from_request(request)
    account=request["account"]
    series=daily(db,account,span)
    running=accumulated(v for _,v in series)
    return {"scope":account,"daily":[{"day":d,**v.as_dict(),"to_date":c.as_dict()} for (d,v),c in zip(series,running)]}


def comparison(db,request):
    current=Period.from_request(request)
    comparator=request.get("prior")
    older=current.previous() if comparator is None else Period.from_request(comparator)
    account=request["account"]
    left,right=band(db,account,older),band(db,account,current)
    return {"prior_period":[older.first,older.until],"current_period":[current.first,current.until],
            "prior":left.as_dict(),"current":right.as_dict(),"change":(right-left).as_dict()}


def cross_accounts(db,request):
    window=Period.from_request(request)
    ordered=request["accounts"]
    if not isinstance(ordered,list) or len(ordered)>128 or len(set(ordered))!=len(ordered):
        raise ValueError("provide a list of up to 128 distinct accounts")
    groups=[]
    overall=Measures()
    for account in ordered:
        measure=band(db,account,window)
        groups.append({"account":account,**measure.as_dict()})
        overall+=measure
    return {"slices":groups,"aggregate":overall.as_dict()}
