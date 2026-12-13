"""Allocate immutable bank entries and retain evidence for every manual decision."""
from collections import Counter
import json
from correspondence.advice import digest,label,packed
from platform_runtime.httpd import Conflict
from .allocation import Unmatched,explicit
from .matching import choose


from .decisions import source, decision, commit


def reconcile(store, request):
    number=label(request["statement"],"bank statement")
    with store.write() as db:
        stmt=source(db,number)
        decisions=[]
        outstanding=[]
        lines=db.execute("SELECT body FROM bank_line WHERE statement=? ORDER BY ordinal",(number,))
        for row in lines:
            line=json.loads(row[0])
            existing=decision(db,stmt["route"],line["entry"])
            if existing:
                decisions.append(existing)
                continue
            try:
                rows=choose(db,stmt["route"],stmt["currency"],line)
            except Unmatched as err:
                outstanding.append({"entry":line["entry"],"reason":err.reason,"references":list(err.references)})
                continue
            decisions.append(commit(db,stmt,line,rows,"bank-file",stmt["digest"]))
        classes=Counter(x["kind"] for x in decisions)
        return {"statement":number,"decisions":decisions,"unresolved":outstanding,"classes":dict(classes)}


def allocate(store, request):
    number=label(request["statement"],"statement")
    entry=label(request["entry"],"bank entry")
    authority=label(request["authority"],"manual clearance reference")
    with store.write() as db:
        stmt=source(db,number)
        row=db.execute("SELECT body FROM bank_line WHERE statement=? AND entry=?",(number,entry)).fetchone()
        if not row:raise ValueError("entry is absent from named statement")
        line=json.loads(row[0])
        if line["kind"]!="payment":raise ValueError("manual apportionment applies to remittances")
        choices=request["allocations"]
        if not isinstance(choices,list):raise ValueError("expected allocation legs")
        proof=digest([authority,number,entry,sorted(choices,key=lambda a:a["reference"])])
        prior=decision(db,stmt["route"],entry)
        if prior:
            if prior["proof"]!=proof:raise Conflict("bank entry already has a different clearance")
            return prior
        try:
            selected=explicit(db,stmt["route"],stmt["currency"],line["amount"],choices)
        except Unmatched as exc:
            raise Conflict(exc.reason) from exc
        return commit(db,stmt,line,selected,authority,proof)
