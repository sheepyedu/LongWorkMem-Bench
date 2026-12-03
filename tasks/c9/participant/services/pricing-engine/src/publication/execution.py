import json
from platform_runtime.httpd import Conflict
from .docket import overview,revision_row
from .terms import Circular,stamp,text


def endorse(store,data):
    desk = data["desk"]
    if desk not in ("treasury-dealing","clearing-control"):
        raise ValueError("unknown approval desk")
    signer = text(data["signer"],"signer identifier")
    at = stamp(data["at"])
    with store.write() as db:
        row=revision_row(db,data)
        receipt=(row["number"],row["revision"])
        previous=db.execute("SELECT signer,at FROM circular_endorsement WHERE number=? AND revision=? AND desk=?",
                            (*receipt,desk)).fetchone()
        if previous:
            if tuple(previous)!=(signer,at):
                raise Conflict("another endorsement occupies this desk")
            return overview(db,row)
        if row["state"]!="open":
            raise Conflict("only the current open revision can receive endorsements")
        terms=Circular.read(json.loads(row["document"]))
        if not terms.issued_at<=at<=terms.effective:
            raise Conflict("signature arrived outside the publication window")
        elsewhere=db.execute("SELECT desk FROM circular_endorsement WHERE number=? AND revision=? AND signer=?",
                             (*receipt,signer)).fetchone()
        if elsewhere:
            raise Conflict("the two approval desks require different signers")
        db.execute("INSERT INTO circular_endorsement VALUES(?,?,?,?,?)",(*receipt,desk,signer,at))
        return overview(db,row)


def activate(store,data):
    at=stamp(data["at"])
    with store.write() as db:
        row=revision_row(db,data)
        if row["state"]=="published":
            return overview(db,row)
        if row["state"]!="open":
            raise Conflict("only the current unexecuted revision can be published")
        result=overview(db,row)
        endorsements=result["endorsed"]
        if len(endorsements)!=2 or max(v["at"] for v in endorsements)>at:
            raise Conflict("both endorsements must predate publication")
        terms=Circular.read(json.loads(row["document"]))
        if at>terms.effective:
            raise Conflict("rates cannot be published retroactively")
        for t in terms.terms:
            old=db.execute("SELECT valid_from FROM tariff WHERE band=? AND unit_code=? AND valid_from>=? LIMIT 1",
                           (t.band,t.currency,terms.effective)).fetchone()
            if old:
                raise Conflict("another executed interval already covers this issuance")
            db.execute("INSERT INTO tariff VALUES(?,?,?,?,?,?,?)",
                       (t.band,t.currency,terms.effective,t.basis_points,t.numerator,t.denominator,terms.number))
        db.execute("UPDATE rate_circular SET state='published' WHERE number=? AND revision=?",
                   (row["number"],row["revision"]))
        return overview(db,revision_row(db,data))
