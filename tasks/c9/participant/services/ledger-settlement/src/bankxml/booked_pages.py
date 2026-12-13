import json
from bankbook.statement import Statement, book
from correspondence.advice import packed
from platform_runtime.httpd import Conflict


def status(db, number):
    file=db.execute("SELECT * FROM bank_page_file WHERE number=?",(number,)).fetchone()
    if file is None:
        raise ValueError("unknown paginated statement")
    ordinals=[r[0] for r in db.execute("SELECT ordinal FROM bank_page WHERE number=? ORDER BY ordinal",(number,))]
    last=file["last_page"]
    maximum=last or ordinals[-1]
    missing=[]
    previous=0
    for at in ordinals+[maximum+1]:
        if previous+1<at:
            missing.append([previous+1,at-1])
        previous=at
    state="receiving"
    receipt=None
    if file["closing_receipt"] is not None:
        state="booked"
        receipt=json.loads(file["closing_receipt"])
    elif last is not None and not missing:
        state="awaiting predecessor"
    return {"number":number,"route":file["route"],"currency":file["currency"],"previous":file["predecessor"],
            "last_page":last,"pages_received":len(ordinals),"missing_through_highest":missing,"state":state,
            "statement":receipt}


def try_close(db, number):
    view=status(db,number)
    if view["state"]!="awaiting predecessor":
        return view
    parent=view["previous"]
    if parent is not None and not db.execute("SELECT 1 FROM bank_statement WHERE number=?",(parent,)).fetchone():
        return view
    rows=db.execute("SELECT ordinal,document FROM bank_page WHERE number=? ORDER BY ordinal",(number,))
    combined=None
    for n,raw in rows:
        page=json.loads(raw)
        if combined is None:
            combined={**page,"lines":list(page["lines"])}
        else:
            if page["opening"]!=combined["closing"] or page["from"]<combined["through"]:
                raise Conflict(f"intermediate booked balances or dates disagree before page {n}")
            combined["through"]=page["through"]
            combined["closing"]=page["closing"]
            combined["lines"].extend(page["lines"])
    receipt=book(db,Statement.read(combined))
    db.execute("UPDATE bank_page_file SET closing_receipt=? WHERE number=?",(packed(receipt),number))
    return status(db,number)
