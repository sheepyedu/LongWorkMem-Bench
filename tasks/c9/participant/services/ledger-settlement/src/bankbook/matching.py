from .identifiers import expand
from .allocation import Unmatched,explicit,open_balance,returned


def eligible(db,route,currency,value_date):
    sql="""SELECT p.reference,p.amount-coalesce(sum(a.amount),0) AS remaining
           FROM bank_payment p LEFT JOIN bank_allocation a ON p.reference=a.reference
           WHERE p.route=? AND p.currency=? AND p.due<=?
           GROUP BY p.reference,p.amount ORDER BY p.due,p.reference"""
    return [(r["reference"],r["remaining"]) for r in db.execute(sql,(route,currency,value_date)) if r["remaining"]]


def choose(db, route, currency, line):
    amount=line["amount"]
    if line["kind"]=="charge":
        return {}
    if line["kind"]=="return":
        return returned(db,route,line["reverses"],amount,line.get("transfer_amounts"))
    refs=[expand(db,route,currency,k) for k in line["references"]]
    if "transfer_amounts" in line:
        amounts=line["transfer_amounts"]
        proposed=[{"reference":ref,"amount":amounts[key]} for ref,key in zip(refs,line["references"],strict=True)]
        return explicit(db,route,currency,amount,proposed)
    if len(refs)==1:
        ref=refs[0]
        return explicit(db,route,currency,amount,[{"reference":ref,"amount":amount}])
    if refs:
        # The old bank bulk convention only conveys line references. Partial
        # bundles require a signed apportionment from the operations desk.
        proposed=[]
        for ref in refs:
            balance=open_balance(db,ref,route,currency)
            proposed.append({"reference":ref,"amount":balance.open})
        return explicit(db,route,currency,amount,proposed)
    candidates=[ref for ref,units in eligible(db,route,currency,line["value_date"]) if units==amount]
    if len(candidates)!=1:
        raise Unmatched("ambiguous-amount" if candidates else "no-eligible-cash-leg",candidates)
    return {candidates[0]:amount}
