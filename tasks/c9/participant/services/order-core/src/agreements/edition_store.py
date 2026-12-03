import json
from hashlib import sha256
from platform_runtime.httpd import Conflict
from .keys import BookingKey
from .lines import Entitlement


from .version_snapshot import digest, current, snapshot


def append(db,key,revision,lines,authority,at,predecessor):
    raw={k:line.record() for k,line in sorted(lines.items())}
    proof=digest({"merchant":key.merchant,"booking":key.booking,"revision":revision,
                  "lines":raw,"authority":authority,"at":at,"previous":predecessor})
    db.execute("INSERT INTO signed_editions(merchant,booking,revision,lines,authority,issued_at,previous,proof) VALUES(?,?,?,?,?,?,?,?)",
               (key.merchant,key.booking,revision,json.dumps(raw,separators=(",",":"),sort_keys=True),authority,at,predecessor,proof))
    return proof


def prior_instruction(db,key,operation,fingerprint):
    old=db.execute("SELECT fingerprint,response FROM amendment_receipts WHERE merchant=? AND booking=? AND operation=?",
                   (key.merchant,key.booking,operation)).fetchone()
    if old is None:return None
    if old["fingerprint"]!=fingerprint:raise Conflict("same instruction was previously signed on other terms")
    return json.loads(old["response"])


def remember(db,key,operation,fingerprint,response):
    db.execute("INSERT INTO amendment_receipts(merchant,booking,operation,fingerprint,response) VALUES(?,?,?,?,?)",
               (key.merchant,key.booking,operation,fingerprint,json.dumps(response,sort_keys=True,separators=(",",":"))))
