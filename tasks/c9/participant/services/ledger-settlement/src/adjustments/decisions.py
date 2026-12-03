from hashlib import sha256
import json
from platform_runtime.httpd import Conflict
from .claims import Claim
from .mandates import accepted,exposure
from .schedule import installment


def signature(r):
    return sha256(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def prior(db,op,proof):
    saved=db.execute("SELECT proof,response FROM claim_action WHERE operation=?",(op,)).fetchone()
    if saved is None:return None
    if saved["proof"]!=proof:raise Conflict("action reference reused with different inputs")
    return json.loads(saved["response"])


def save(db,r,proof,value):
    db.execute("INSERT INTO claim_action VALUES(?,?,?,?,?)",(r["operation"],r["claim_id"],r["at"],proof,json.dumps(value)))
    return value


def file_claim(store,r):
    claim=Claim(r["claim_id"],r["customer"],r["booking"],r["amount"],r["at"],"pending",0)
    if not claim.identifier or type(claim.amount) is not int or claim.amount<1 or type(claim.opened) is not int:
        raise ValueError("invalid correction request")
    proof=signature(r)
    with store.write() as db:
        known=prior(db,r["operation"],proof)
        if known is not None:return known
        if db.execute("SELECT 1 FROM settlement_claim WHERE claim_id=?",(claim.identifier,)).fetchone():
            raise Conflict("claim reference already registered")
        available=exposure(db,claim.customer,claim.booking)
        if available["available"]<claim.amount:raise Conflict("value already reserved or returned")
        db.execute("INSERT INTO settlement_claim VALUES(?,?,?,?,?,?,?)",
                   (claim.identifier,claim.customer,claim.booking,claim.amount,claim.opened,claim.status,claim.version))
        return save(db,r,proof,{"claim_id":claim.identifier,"status":claim.status,"version":0})


def decide(store,r):
    proof=signature(r)
    with store.write() as db:
        known=prior(db,r["operation"],proof)
        if known is not None:return known
        row=db.execute("SELECT * FROM settlement_claim WHERE claim_id=?",(r["claim_id"],)).fetchone()
        if row is None:raise ValueError("unknown correction claim")
        old=Claim.restore(row)
        new=old.transition(r["action"],r["version"],r["at"])
        result={"claim_id":old.identifier,"status":new.status,"version":new.version}
        if new.status=="posted":
            terms,applied=accepted(db,old.customer,old.booking)
            legs=installment(terms,applied,old.amount)
            db.execute("UPDATE original_mandate SET applied=applied+? WHERE customer=? AND booking=?",
                       (old.amount,old.customer,old.booking))
            result["movement"]=legs.as_dict()
        db.execute("UPDATE settlement_claim SET status=?,version=? WHERE claim_id=?",(new.status,new.version,old.identifier))
        return save(db,r,proof,result)
