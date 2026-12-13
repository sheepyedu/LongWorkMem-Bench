"""File enrolled turnover or a returned invoice. Each customer's register is currency-specific."""
import json
from platform_runtime.httpd import Conflict
from publication.original_circular import integral, text
from .agreement import encode
from .credits import adjustment, earned
from .register import append, existing, terms_at


def particulars(form):
    kind=form["kind"]
    if kind not in ("purchase","credit"):
        raise ValueError("unsupported allowance operation")
    currency=form["denomination"]
    if currency not in ("EUR","USD"):
        raise ValueError("unsupported allowance denomination")
    return {"kind":kind, "programme":text(form["programme"],"programme"),"owner":text(form["owner"],"merchant"),
            "lot":text(form["lot"],"purchase lot"),"operation":text(form["operation"],"filing reference"),
            "event":integral(form["event"],"business time",0,2**62),"denomination":currency,
            "principal":integral(form["principal"],"turnover",1,10**15)}


def post(store, form):
    request=particulars(form)
    with store.write() as db:
        return record(db,request)


def post_file(store, form):
    entries=form["entries"]
    if not isinstance(entries,list) or not 1<=len(entries)<=256:
        raise ValueError("allowance filing must contain one to 256 entries")
    requests=[particulars(row) for row in entries]
    with store.write() as db:
        return {"receipts":[record(db,request) for request in requests]}


def record(db, request):
    old=existing(db,request["operation"],request)
    if old is not None:
        return old
    key=(request["programme"],request["owner"],request["lot"])
    state=db.execute("SELECT body,returned,withdrawn FROM allowance_lot WHERE programme=? AND owner=? AND lot=?",key).fetchone()
    direction=1 if request["kind"]=="purchase" else -1
    if direction>0:
        if state:
            raise Conflict("purchase lot already registered")
        issue,signature=terms_at(db,key[0],request["event"])
        if issue.denomination!=request["denomination"]:
            raise ValueError("invoice and signed allowance use different denominations")
        # Enrolment uses the turnover posted to this merchant to date; the tariff
        # edition is selected on the invoice's business clock, even for a late filing.
        counter=db.execute("SELECT turnover FROM allowance_account WHERE programme=? AND owner=?",key[:2]).fetchone()
        opening=counter[0] if counter else 0
        pieces=issue.earned_segments(opening,request["principal"])
        benefit=earned(pieces)
        lot={"lot":key[2],"principal":request["principal"],"allowance":benefit,
             "edition":issue.edition,"signed_terms":signature,"credit_method":issue.credit_method,
             "event":request["event"],"denomination":issue.denomination,"opening":opening,"tranches":pieces}
        db.execute("INSERT INTO allowance_lot VALUES(?,?,?,?,0,0)",(*key,encode(lot)))
        carried=0
    else:
        if not state:
            raise ValueError("return lacks a registered purchase")
        lot=json.loads(state["body"])
        if request["denomination"]!=lot["denomination"] or request["event"]<lot["event"]:
            raise ValueError("credit predates the purchase or changes denomination")
        edit=adjustment(lot,state["returned"],state["withdrawn"],request["principal"])
        db.execute("UPDATE allowance_lot SET returned=?,withdrawn=? WHERE programme=? AND owner=? AND lot=?",
                   (edit["returned"],edit["withdrawn"],*key))
        benefit=edit["credit"]
        carried=edit["returned"]
    principal=direction*request["principal"]
    allowance=direction*benefit
    prior=db.execute("SELECT turnover,allowance FROM allowance_account WHERE programme=? AND owner=?",key[:2]).fetchone()
    previous=(0,0) if prior is None else tuple(prior)
    if any(not 0<=start+delta<2**63 for start,delta in zip(previous,(principal,allowance),strict=True)):
        raise ValueError("merchant totals outside the supported register")
    db.execute("INSERT INTO allowance_account VALUES(?,?,?,?) ON CONFLICT(programme,owner) DO UPDATE SET "
               "turnover=turnover+excluded.turnover,allowance=allowance+excluded.allowance",(*key[:2],principal,allowance))
    total=db.execute("SELECT turnover,allowance FROM allowance_account WHERE programme=? AND owner=?",key[:2]).fetchone()
    if min(total)<0:
        raise Conflict("merchant allowance register has a negative balance")
    return append(db,request,{"programme":key[0],"owner":key[1],"lot":key[2],"operation":request["operation"],
        "event":request["event"],"edition":lot["edition"],"signed_terms":lot["signed_terms"],
        "principal":principal,"allowance":allowance,"lot_credits":carried,
        "account_turnover":total[0],"account_allowance":total[1]})
