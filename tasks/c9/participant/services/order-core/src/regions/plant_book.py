"""Keep original signed evidence and conflicting observations as filed, even after a later change."""
from hashlib import sha256
import json
from .attestation import Attestation,installed_keys,packed


from .registry_fields import instant, identifier, checked_page


def filing(store,data):
    doc=Attestation.open(data["envelope"],installed_keys())
    received=instant(data["received_at"])
    subject=sha256(packed(doc.subject())).hexdigest()
    form=doc.statement
    with store.write() as db:
        known=db.execute("SELECT ordinal,received FROM plant_filing WHERE digest=?",(doc.digest,)).fetchone()
        if known is None:
            ordinal=db.execute(
                "INSERT INTO plant_filing(digest,subject,customer,zone,generation,phase,signer,effective,disposition,ticket,"
                "received,key_digest,envelope) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (doc.digest,subject,form.tenant,form.market,form.generation,form.phase,form.signer,form.effective,
                 form.state,form.ticket,received,doc.key_digest,packed(doc.envelope()).decode())
            ).lastrowid
        else:
            ordinal,received=known
        return {"filing":ordinal,"received_at":received,"digest":doc.digest,"office":form.signer,"issuer":doc.key_digest}


def read_filing(store,data):
    digest=identifier(data["digest"],"filing digest")
    db=store.connect()
    original=db.execute("SELECT * FROM plant_filing WHERE digest=?",(digest,)).fetchone()
    if original is None:
        raise ValueError("unknown receipt")
    return {"filing":original["ordinal"],"received_at":original["received"],"digest":original["digest"],
            "issuer":original["key_digest"],"envelope":json.loads(original["envelope"])}


def query_scope(data):
    filters=["received<=?", "effective<=?"]
    args=[instant(data["known_at"]),instant(data["effective_by"])]
    terms={}
    for attribute in ("customer","zone","generation","signer","phase"):
        if attribute not in data:continue
        value=identifier(data[attribute],attribute)
        filters.append(attribute+"=?")
        args.append(value)
        terms[attribute]=value
    return " AND ".join(filters),args,terms


def search(store,data):
    where,args,_=query_scope(data)
    offset,limit=checked_page(data)
    query=("SELECT ordinal,digest,customer,zone,generation,phase,signer,effective,received,ticket,disposition "
           "FROM plant_filing WHERE ordinal>? AND "+where+" ORDER BY ordinal LIMIT ?")
    rows=store.connect().execute(query,[offset,*args,limit+1]).fetchall()
    return {"records":[dict(r) for r in rows[:limit]],"next":rows[limit-1]["ordinal"] if len(rows)>limit else None}
