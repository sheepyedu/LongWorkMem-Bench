from .receiving import held
from .codec import instant

def pending(head,rows,ledger):
    for row in rows:
        v=row["values"];uid=row["uid"]
        if None in v.values():continue
        channel=v["channel"]
        for a in "ABCD":
            prior=held(ledger,a).get(uid)
            active=(a==channel and v["status"]=="CONFIRMED")
            if active and (not prior or prior["status"]!="CONFIRMED" or instant(prior["utc"])!=instant(row["due"])):
                yield a,dict(uid=uid,status="CONFIRMED",utc=row["due"])
            elif not active and prior and prior["status"]=="CONFIRMED":
                yield a,dict(uid=uid,status="CANCELLED",utc=row["due"])
