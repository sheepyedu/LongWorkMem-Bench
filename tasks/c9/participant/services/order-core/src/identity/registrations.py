from platform_runtime.httpd import Conflict
from .handles import Subject,normalized


def register(store,r):
    subject=Subject.read(r)
    epoch=r["registered"]
    edition=subject.edition(epoch,r["intake"])
    with store.write() as db:
        prior=db.execute("SELECT * FROM party_registration WHERE party_id=?",(subject.original(),)).fetchone()
        if prior:
            if (prior["registered"],prior["intake"])!=(epoch,r["intake"]):
                raise Conflict("original party already registered by another intake")
            return {"party":prior["party_id"],"registration":prior["registration"]}
        db.execute("INSERT INTO party_registration VALUES(?,?,?,?,?,?,?)",(subject.original(),subject.owner,
                   subject.market,subject.sales_key,epoch,r["intake"],edition))
    return {"party":subject.original(),"registration":edition}


def registration(db,party):
    row=db.execute("SELECT * FROM party_registration WHERE party_id=?",(party,)).fetchone()
    if row is None:raise ValueError("unknown registered party")
    return dict(row)


def by_owner(store,r):
    owner=normalized(r["owner"])
    rows=store.connect().execute("SELECT * FROM party_registration WHERE owner=? AND registered<=? ORDER BY registered,party_id",
                                 (owner,r["as_of"])).fetchall()
    return {"registrations":[dict(row) for row in rows]}
