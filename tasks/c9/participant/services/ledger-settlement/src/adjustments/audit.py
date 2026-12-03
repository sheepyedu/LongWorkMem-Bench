import json
from .mandates import exposure


def lookup(store,r):
    db=store.connect()
    state=exposure(db,r["customer"],r["booking"])
    claims=[dict(x) for x in db.execute("SELECT claim_id,amount,opened,status,version FROM settlement_claim "
                "WHERE customer=? AND booking=? ORDER BY opened,claim_id",(r["customer"],r["booking"]))]
    posted=sum(c["amount"] for c in claims if c["status"]=="posted")
    state["matches_claim_journal"]=state["posted_corrections"]==posted
    return {"exposure":state,"claims":claims}


def history(store,r):
    result=[]
    for row in store.connect().execute("SELECT operation,epoch,proof,response FROM claim_action WHERE claim_id=? ORDER BY rowid",(r["claim_id"],)):
        result.append({"operation":row["operation"],"epoch":row["epoch"],"request_sha256":row["proof"],
                       "result":json.loads(row["response"])})
    return {"items":result}
