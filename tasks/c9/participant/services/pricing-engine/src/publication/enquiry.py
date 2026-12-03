import json
from .docket import overview,submit
from .execution import activate,endorse
from .terms import integral,text


def history(store,data):
    number=text(data["number"],"circular number")
    after=integral(data.get("after",0),"prior revision",0,4096)
    limit=integral(data.get("limit",16),"page size",1,64)
    db=store.connect()
    with store.write():
        rows=db.execute("SELECT * FROM rate_circular WHERE number=? AND revision>? ORDER BY revision LIMIT ?",
                        (number,after,limit+1)).fetchall()
        records=[{**overview(db,row),"document":json.loads(row["document"])} for row in rows[:limit]]
        return {"editions":records,"next":rows[limit-1]["revision"] if len(rows)>limit else None}


ROUTES={"/v1/circular-submit":submit,"/v1/circular-endorse":endorse,
        "/v1/circular-publish":activate,"/v1/circular-history":history}
