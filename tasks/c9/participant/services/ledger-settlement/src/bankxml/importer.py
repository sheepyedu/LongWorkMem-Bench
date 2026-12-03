"""Atomic import of one or more booked cash statements in a correspondent message."""
import json
from bankbook.identifiers import expand
from bankbook.statement import Statement,book
from correspondence.advice import digest,label,packed
from platform_runtime.httpd import Conflict
from . import elements,entries
from .amounts import endpoints


from .message_booking import post_message, resolve_aliases
from .booked_pages import status, try_close

def read_statement(reader, stmt):
    number=label(reader.text(stmt,"Id"),"statement number")
    account=reader.one(stmt,"Acct")
    route=reader.choice(account,("Id/Othr/Id","Id/IBAN"))
    currency=reader.text(account,"Ccy")
    if currency!="EUR":
        raise ValueError("this cash file is not denominated in EUR cents")
    opening,closing=endpoints(reader,stmt,currency)
    movements=[]
    running=opening[1]
    for node in reader.all(stmt,"Ntry"):
        line=entries.decode(reader,node,currency,running)
        movements.append(line)
        running=line["balance"]
    return {"number":number,"route":route,"currency":currency,"from":opening[0],
            "through":closing[0],"opening":opening[1],"closing":closing[1],"lines":movements}


def ingest(store, request):
    reader,asset=elements.document(request["xml"])
    message=label(reader.text(asset,"GrpHdr/MsgId"),"bank message")
    raw=[]
    for node in reader.all(asset,"Stmt"):
        page=elements.statement_page(reader,asset,node)
        elements.check_page_balances(reader,node,page)
        entry=read_statement(reader,node)
        if page is not None:
            return file_page(store,request,message,reader.namespace,reader.version,entry,*page)
        raw.append(entry)
    return post_message(store,request,message,reader.namespace,reader.version,raw)


def file_page(store,request,message,namespace,version,source,ordinal,terminal):
    number=source["number"]
    prior=request.get("previous",{})
    if not isinstance(prior,dict) or set(prior)-{number}:
        raise ValueError("unknown account statement in predecessor declaration")
    parent=prior.get(number)
    source={**source,"previous":parent}
    # Validate this page in isolation even when its neighbour has not arrived.
    Statement.read(source)
    signature=digest([namespace,ordinal,terminal,source])
    with store.write() as db:
        former=db.execute("SELECT intake_digest,response FROM bank_message WHERE message_id=?",(message,)).fetchone()
        if former is not None:
            if former["intake_digest"]!=signature:
                raise Conflict("bank message changed after filing")
            return json.loads(former["response"])
        file=db.execute("SELECT * FROM bank_page_file WHERE number=?",(number,)).fetchone()
        if file is None:
            db.execute("INSERT INTO bank_page_file(number,route,currency,namespace,predecessor) VALUES(?,?,?,?,?)",
                       (number,source["route"],source["currency"],namespace,parent))
        else:
            if (file["route"],file["currency"],file["namespace"],file["predecessor"])!=(source["route"],source["currency"],namespace,parent):
                raise Conflict("statement continuation changes the account, edition or predecessor")
            if file["last_page"] is not None and (ordinal>file["last_page"] or terminal!=(ordinal==file["last_page"])):
                raise Conflict("page lies outside the previously declared ending")
        duplicate=db.execute("SELECT fingerprint FROM bank_page WHERE number=? AND ordinal=?",(number,ordinal)).fetchone()
        if duplicate:
            if duplicate[0]!=signature:
                raise Conflict("another edition of this page has already been filed")
        else:
            if terminal and db.execute("SELECT 1 FROM bank_page WHERE number=? AND ordinal>?",(number,ordinal)).fetchone():
                raise Conflict("closing page would discard a received continuation")
            resolved=resolve_aliases(db,source)
            # Reject a bad neighbour as soon as the pair exists. A failed page can
            # then be resubmitted without losing or overwriting older valid pages.
            neighbors=db.execute("SELECT ordinal,document FROM bank_page WHERE number=? AND ordinal IN (?,?)",
                                 (number,ordinal-1,ordinal+1))
            for index,body in neighbors:
                peer=json.loads(body)
                left,right=(peer,resolved) if index<ordinal else (resolved,peer)
                if left["closing"]!=right["opening"] or left["through"]>right["from"]:
                    raise Conflict("adjacent bank pages disagree on dates or money")
            db.execute("INSERT INTO bank_page VALUES(?,?,?,?,?,?)",
                       (number,ordinal,int(terminal),signature,packed(resolved),message))
            if terminal:
                db.execute("UPDATE bank_page_file SET last_page=? WHERE number=?",(ordinal,number))
        state=try_close(db,number)
        result={"message":message,"format":version,"page":ordinal,"last":terminal,"file":state,
                "statements":[state["statement"]] if state["state"]=="booked" else []}
        db.execute("INSERT INTO bank_message VALUES(?,?,?,?)",(message,namespace,signature,packed(result)))
        return result


def page_status(store, request):
    db=store.connect()
    db.execute("BEGIN")
    try:
        return status(db,label(request["number"],"statement number"))
    finally:
        db.rollback()


def finish_pages(store,request):
    with store.write() as db:
        return try_close(db,label(request["number"],"statement number"))
