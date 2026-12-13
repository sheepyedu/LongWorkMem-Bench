from bisect import bisect_right
from treasury.portfolio import apply_rider


def round_atom(n,d):
    q,r=divmod(n,d)
    return q+int(r*2>d or (r*2==d and q%2==1))


def quotes(store,items):
    if not isinstance(items,list) or not 1<=len(items)<=1024:raise ValueError("invalid batch")
    db=store.connect()
    # The owned database can receive new effective-dated rows while other pricing workers are active.
    version=(db.execute("PRAGMA data_version").fetchone()[0],db.total_changes)
    memo=getattr(store.local,"rate_index",None)
    if memo is None or memo[0]!=version:
        groups={}
        for row in db.execute("SELECT * FROM tariff ORDER BY valid_from"):
            key=row["band"],row["unit_code"]
            starts,rows=groups.setdefault(key,([],[]));starts.append(row["valid_from"]);rows.append(dict(row))
        memo=store.local.rate_index=(version,groups)
    out=[]
    for request in items:
        starts,rows=memo[1][request["rate_band"],request["unit_code"]]
        i=bisect_right(starts,request["committed_at"])-1
        if i<0:raise ValueError("no effective tariff")
        rule=rows[i]
        rate=request.get("commission_bps")
        if rate is None:rate=rule["rate_bps"]
        amount=request["base_units"]
        if type(amount) is not int or amount<0 or type(rate) is not int or not 0<=rate<=10000:raise ValueError("invalid quote basis")
        gross=round_atom(amount*100*rule["fx_num"],rule["fx_den"])
        fee=round_atom(gross*rate,10000)
        result={"next_mark":starts[i+1] if i+1<len(starts) else None,"gross_atoms":gross,"fee_atoms":fee,
                   "net_atoms":gross-fee,"rate_origin":rule["authority"],"effective_from":rule["valid_from"]}
        out.append(apply_rider(request,result))
    return out
