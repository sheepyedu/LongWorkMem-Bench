"""Read the correspondent's payment-status notices against its actual outgoing transfer file."""
from datetime import datetime,timezone
from hashlib import sha256
import json
import re
from bankbook.payments import outbound_file
from correspondence.advice import digest,label,packed
from platform_runtime.httpd import Conflict
from .amounts import cash,minor_text
from .elements import document

from .reply_codes import VERSIONS, STATES, FINAL, message_id, instant, disposition, reasons
from .original_payment import original_file, original_totals


def transfer_decisions(reader,block,batch,group_state,group_reasons,currency):
    available={t["end_to_end"]:t for t in batch["transfers"]}
    fallback=disposition(reader,block,"PmtInfSts",aggregate=True)
    batch_reasons=reasons(reader,block)
    used=set()
    lines=[]
    for tx in reader.all(block,"TxInfAndSts"):
        end=message_id(reader.text(tx,"OrgnlEndToEndId"),"customer transfer reference")
        if end not in available or end in used:
            raise Conflict("unknown or repeated transfer on the original batch")
        used.add(end)
        transfer=available[end]
        amount=reader.one(tx,"OrgnlTxRef/Amt/InstdAmt",True)
        if amount is not None and cash(amount,currency)!=transfer["amount"]:
            raise Conflict("instructed cash differs from the original instruction")
        state=disposition(reader,tx,"TxSts",aggregate=False)
        if state is None:
            raise ValueError("a transaction detail requires its own payment status")
        if fallback in FINAL and state!=fallback:
            raise Conflict("detailed status contradicts the terminal batch disposition")
        if group_state in FINAL and state!=group_state:
            raise Conflict("detailed status contradicts the terminal file disposition")
        lines.append({"reference":transfer["reference"],"state":state,"reasons":reasons(reader,tx),
                      "bank_id":reader.text(tx,"AcctSvcrRef",True),"basis":"transfer","confirmed_amount":amount is not None})
    # Under this correspondent agreement PART covers only the named transfers.
    inherited=fallback if fallback is not None else group_state
    if group_state in FINAL and fallback is not None and fallback!=group_state:
        raise Conflict("batch status contradicts its terminal file")
    if inherited and inherited!="PART":
        for key,transfer in available.items():
            if key not in used:
                lines.append({"reference":transfer["reference"],"state":inherited,
                              "reasons":batch_reasons if fallback else group_reasons,
                              "bank_id":None,"basis":"batch" if fallback else "file"})
    return lines,{"batch":batch["batch"],"status":fallback,"reasons":batch_reasons}


def read_notice(db,xml):
    reader,report=document(xml,VERSIONS,"CstmrPmtStsRpt")
    head=reader.one(report,"GrpHdr")
    number=message_id(reader.text(head,"MsgId"),"bank report identifier")
    bank=reader.text(head,"InitgPty/Nm")
    created=instant(reader.text(head,"CreDtTm"))
    group=reader.one(report,"OrgnlGrpInfAndSts")
    message=message_id(reader.text(group,"OrgnlMsgId"),"outbound payment identifier")
    kind=reader.text(group,"OrgnlMsgNmId",True)
    if kind is not None and kind!="pain.001.001.03":
        raise ValueError("status refers to an unsupported payment instruction")
    state=disposition(reader,group,"GrpSts",aggregate=True)
    notices=reasons(reader,group)
    original=original_file(db,message)
    if bank!=original["route"]:
        raise Conflict("bank did not receive the original payment file")
    totals=original_totals(reader,group,original)
    declarations=[]
    batches={b["batch"]:b for b in original["batches"]}
    used=set()
    lines=[]
    for block in reader.all(report,"OrgnlPmtInfAndSts"):
        key=message_id(reader.text(block,"OrgnlPmtInfId"),"batch number")
        if key in used or key not in batches:
            raise Conflict("unrecognized or repeated status batch")
        used.add(key)
        counts=original_totals(reader,block,batches[key])
        affected,declared=transfer_decisions(reader,block,batches[key],state,notices,original["currency"])
        declarations.append({**declared,"reported_totals":counts})
        lines.extend(affected)
    if state and state!="PART":
        for key,batch in batches.items():
            if key not in used:
                lines.extend({"reference":t["reference"],"state":state,"reasons":notices,"bank_id":None,
                              "basis":"file"} for t in batch["transfers"])
    if not lines:
        raise ValueError("the bank report identifies no payment disposition")
    lines.sort(key=lambda x:x["reference"])
    return {"bank":bank,"notice":number,"created":created,"message":message,"original_seal":original["seal"],
              "group":state,"group_reasons":notices,"lines":lines,"original_type":kind,"reported_totals":totals,
            "batch_declarations":sorted(declarations,key=lambda row:row["batch"])}


def receive(store,form):
    xml=form["xml"]
    with store.write() as db:
        accepted=read_notice(db,xml)
        bank,number,message,created=(accepted[k] for k in ("bank","notice","message","created"))
        lines=accepted["lines"]
        content=digest(accepted)
        old=db.execute("SELECT content_seal,receipt FROM bank_status_message WHERE route=? AND notice=?",(bank,number)).fetchone()
        if old:
            if old["content_seal"]!=content:
                raise Conflict("bank message number was reissued with different terms")
            return json.loads(old["receipt"])
        cursor=db.execute("""INSERT INTO bank_status_message(route,notice,original,created,content_seal,receipt)
                             VALUES(?,?,?,?,?,?)""",(bank,number,message,created,content,""))
        filing=cursor.lastrowid
        receipt={"bank":bank,"notice":number,"original":message,"filing":filing,"lines":len(lines),"seal":content}
        db.executemany("INSERT INTO bank_status_line VALUES(?,?,?,?,?,?)",
                       [(filing,x["reference"],x["state"],packed(x["reasons"]),x["bank_id"],x["basis"]) for x in lines])
        db.execute("UPDATE bank_status_message SET receipt=? WHERE filing=?",(packed(receipt),filing))
        db.execute("INSERT INTO bank_status_source VALUES(?,?,?,?)",
                   (filing,packed(accepted),xml,sha256(xml.encode()).hexdigest()))
        return receipt


def status_summary(events):
    if not events:
        return {"state":"unreported","source":[]}
    terminal=[e for e in events if e["status"] in FINAL]
    if terminal:
        states={e["status"] for e in terminal}
        result=next(iter(states)) if len(states)==1 else "contested"
        return {"state":result,"source":[e["notice"] for e in terminal]}
    # The bank's creation time orders its own messages. A late arrival does not
    # supersede a newer opinion. Conflicting opinions at one instant remain visible.
    latest=events[-1]["created"]
    simultaneous=[e for e in events if e["created"]==latest]
    states={e["status"] for e in simultaneous}
    return {"state":next(iter(states)) if len(states)==1 else "contested",
            "source":[e["notice"] for e in simultaneous]}


def history(store,form):
    reference=label(form["reference"],"payment reference")
    db=store.connect()
    db.execute("BEGIN")
    try:
        payment=db.execute("SELECT route,amount FROM bank_payment WHERE reference=?",(reference,)).fetchone()
        if not payment:
            raise ValueError("unknown payment instruction")
        cut=form.get("through_notice")
        if cut is None:
            through=db.execute("SELECT coalesce(max(filing),0) FROM bank_status_message").fetchone()[0]
        else:
            past=db.execute("SELECT filing FROM bank_status_message WHERE route=? AND notice=?",
                            (payment["route"],message_id(cut,"bank notice"))).fetchone()
            if not past:
                raise ValueError("unknown notice at the receiving bank")
            through=past[0]
        rows=db.execute("""SELECT m.notice,m.created,m.filing,l.status,l.reason,l.bank_id,l.basis
                           FROM bank_status_line l JOIN bank_status_message m ON m.filing=l.filing
                           WHERE l.reference=? AND m.filing<=? ORDER BY m.created,m.notice""",(reference,through))
        events=[]
        for row in rows:
            event=dict(row)
            event["reasons"]=json.loads(event.pop("reason"))
            events.append(event)
        answer={"reference":reference,"amount":payment["amount"],"through_filing":through,
                "report":status_summary(events),"events":events}
        return answer
    finally:
        db.rollback()


def original_notice(store,form):
    bank=label(form["bank"],"issuing bank")
    number=message_id(form["notice"],"bank report identifier")
    db=store.connect()
    db.execute("BEGIN")
    try:
        row=db.execute("""SELECT m.filing,m.content_seal,m.receipt,s.normalized,s.original_xml,s.transport_sha
            FROM bank_status_message m LEFT JOIN bank_status_source s ON s.filing=m.filing
            WHERE m.route=? AND m.notice=?""",(bank,number)).fetchone()
        if row is None:
            raise ValueError("unknown correspondent notice")
        if row["original_xml"] is None:
            raise Conflict("the first transport copy was not retained by this edition")
        reconstructed=read_notice(db,row["original_xml"])
        if (sha256(row["original_xml"].encode()).hexdigest()!=row["transport_sha"] or
                packed(reconstructed)!=row["normalized"] or digest(reconstructed)!=row["content_seal"]):
            raise Conflict("original status file disagrees with the registered bank opinion")
        stored=[tuple(r) for r in db.execute("""SELECT reference,status,reason,bank_id,basis FROM bank_status_line
                       WHERE filing=? ORDER BY reference""",(row["filing"],))]
        claimed=[(x["reference"],x["state"],packed(x["reasons"]),x["bank_id"],x["basis"]) for x in reconstructed["lines"]]
        if stored!=claimed:
            raise Conflict("filed transfer history differs from the correspondent's notice")
        return {"receipt":json.loads(row["receipt"]),"transport_sha":row["transport_sha"],"xml":row["original_xml"],
                "terms":reconstructed}
    finally:
        db.rollback()


ROUTES={"/v1/outbound-file":outbound_file,"/v1/bank-status-message":receive,"/v1/bank-status-history":history,
        "/v1/bank-status-original":original_notice}
