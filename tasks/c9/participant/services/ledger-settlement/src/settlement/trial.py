from .accounts import CHART,BY_ROLE
from .currencies import REGISTER
from .vectors import Leg,Vector


def presentation(store,r):
    cohort=r["cohort"];first,until=r["from"],r["until"]
    if not first<until:raise ValueError("invalid trial window")
    rows=store.connect().execute("SELECT l.account,sum(l.signed_atoms) AS balance,count(*) AS movements "
        "FROM legs l JOIN journal j ON j.position=l.position WHERE j.cohort=? AND j.effective_at>=? AND j.effective_at<? "
        "GROUP BY l.account ORDER BY l.account",(cohort,first,until)).fetchall()
    output=[];control=0
    for row in rows:
        a=BY_ROLE[row["account"]];amount=row["balance"]
        output.append({"code":a.number,"title":a.title,"side":a.side,"balance":amount,
                       "display_balance":a.display(amount),"movements":row["movements"]})
        control+=amount
    return {"cohort":cohort,"accounts":output,"control_difference":control}


def identity_trace(store,r):
    rows=store.connect().execute("SELECT j.position,j.journal_ref,l.account,l.signed_atoms "
        "FROM journal j JOIN legs l ON j.position=l.position WHERE j.cohort=? AND j.booking_ref=? "
        "ORDER BY j.position,l.account",(r["cohort"],r["booking"])).fetchall()
    by_ref={}
    for row in rows:
        by_ref.setdefault(row["journal_ref"],[]).append(Leg(row["account"],row["signed_atoms"]))
    return {"movements":[{"journal_ref":key,"legs":Vector("EUR",legs).rendered()} for key,legs in by_ref.items()]}


def currencies(store,r):
    den=REGISTER[r["currency"]]
    value=den.amount(r["amount"],cash=r.get("cash",False))
    return {"units":value,"canonical":den.print(value,cash=r.get("cash",False))}


ROUTES={"/v1/chart-trial":presentation,"/v1/booking-legs":identity_trace,"/v1/amount-representation":currencies}
