"""Produce the bank desk's booked EUR statement using its historical message edition."""
from xml.etree import ElementTree as ET


def text(parent,name,value):
    child=ET.SubElement(parent,name)
    child.text=str(value)
    return child


def money(node,name,units):
    amount=abs(units)
    child=text(node,name,f"{amount//100}.{amount%100:02d}")
    child.set("Ccy","EUR")
    return child


def build(data, version, aliases, page=None):
    namespace="urn:iso:std:iso:20022:tech:xsd:camt.053.001."+version
    doc=ET.Element("Document",xmlns=namespace)
    message=ET.SubElement(doc,"BkToCstmrStmt")
    group=ET.SubElement(message,"GrpHdr")
    suffix=("/"+str(page[0])) if page else ""
    text(group,"MsgId","S-"+data["number"]+suffix)
    text(group,"CreDtTm",data["through"]+"T18:00:00Z")
    stmt=ET.SubElement(message,"Stmt")
    text(stmt,"Id",data["number"])
    if page:
        n,last=page
        marker=ET.SubElement(stmt,"StmtPgntn") if version=="08" else ET.SubElement(group,"MsgPgntn")
        text(marker,"PgNb",str(n))
        text(marker,"LastPgInd","true" if last else "false")
    text(stmt,"CreDtTm",data["through"]+"T18:00:00Z")
    account=ET.SubElement(stmt,"Acct")
    text(ET.SubElement(ET.SubElement(account,"Id"),"Othr"),"Id",data["route"])
    text(account,"Ccy","EUR")
    for code,value,at in (("OPBD",data["opening"],data["from"]),("CLBD",data["closing"],data["through"])):
        balance=ET.SubElement(stmt,"Bal")
        kind=ET.SubElement(balance,"Tp")
        text(ET.SubElement(kind,"CdOrPrtry"),"Cd",code)
        if page and ((code=="OPBD" and page[0]>1) or (code=="CLBD" and not page[1])):
            text(ET.SubElement(kind,"SubTp"),"Cd","INTM")
        money(balance,"Amt",value)
        text(balance,"CdtDbtInd","CRDT" if value>=0 else "DBIT")
        text(ET.SubElement(balance,"Dt"),"Dt",at)
    for row in data["lines"]:
        entry=ET.SubElement(stmt,"Ntry")
        text(entry,"NtryRef",row["entry"])
        money(entry,"Amt",row["amount"])
        text(entry,"CdtDbtInd","DBIT" if row["amount"]>0 else "CRDT")
        if row["kind"]=="return":text(entry,"RvslInd","true")
        if version=="02":text(entry,"Sts","BOOK")
        else:text(ET.SubElement(entry,"Sts"),"Cd","BOOK")
        text(ET.SubElement(entry,"BookgDt"),"Dt",row["booked"])
        text(ET.SubElement(entry,"ValDt"),"Dt",row["value_date"])
        text(entry,"AcctSvcrRef",row["entry"])
        banktype=ET.SubElement(ET.SubElement(entry,"BkTxCd"),"Prtry")
        text(banktype,"Cd","SERVICE_FEE" if row["kind"]=="charge" else "COMMERCIAL_WIRE")
        if row["references"] or row["kind"]=="return":
            details=ET.SubElement(entry,"NtryDtls")
            for ref in row["references"]:
                tx=ET.SubElement(details,"TxDtls")
                text(ET.SubElement(tx,"Refs"),"EndToEndId",aliases[ref])
                if "transfer_amounts" in row:
                    transaction=ET.SubElement(ET.SubElement(tx,"AmtDtls"),"TxAmt")
                    money(transaction,"Amt",row["transfer_amounts"][ref])
            if row["kind"]=="return":
                tx=ET.SubElement(details,"TxDtls")
                text(ET.SubElement(tx,"RmtInf"),"Ustrd","RETURN OF "+row["reverses"])
    return ET.tostring(doc,encoding="unicode")


def page_messages(data, edition, aliases, cuts):
    rows=data["lines"]
    stops=[0,*cuts,len(rows)]
    if sorted(set(stops))!=stops or len(stops)<3:
        raise ValueError("page cuts must separate actual transactions")
    messages=[]
    opening=data["opening"]
    for ordinal,(first,last) in enumerate(zip(stops,stops[1:]),1):
        subset=rows[first:last]
        final=last==len(rows)
        page={**data,"lines":subset,"opening":opening,"closing":subset[-1]["balance"],
              "from":data["from"] if first==0 else subset[0]["booked"],
              "through":data["through"] if final else subset[-1]["booked"]}
        messages.append({"xml":build(page,edition,aliases,(ordinal,final)),
                         "previous":{data["number"]:data.get("previous")}})
        opening=page["closing"]
    if opening!=data["closing"]:raise ValueError("publisher's last closing balance differs")
    return messages


def deliver_pages(line,data,edition,aliases,cuts):
    from ..protocol import fields,CandidateFailure
    pages=page_messages(data,edition,aliases,cuts)
    number=data["number"]
    received={}
    for index in [len(pages)-1,*range(len(pages)-1)]:
        envelope=pages[index]
        reply=line.request("ledger","bank-message",envelope)
        fields(reply,{"page":int,"last":bool,"file":dict,"statements":list,"message":str})
        fields(reply["file"],{"missing_through_highest":list})
        if reply["page"]!=index+1 or reply["last"]!=(index+1==len(pages)):
            raise CandidateFailure("bank receipt identifies a different page")
        received[index]=reply
        view=line.request("ledger","bank-page-status",{"number":number})
        fields(view,{"state":str})
        if "statement" not in view:raise CandidateFailure("bank status omitted the statement")
        if len(received)<len(pages):
            if view["state"]!="receiving" or reply["statements"] or view["statement"] is not None:
                raise CandidateFailure("partial bank balances became an official statement")
        elif view["state"]!="booked" or len(reply["statements"])!=1:
            raise CandidateFailure("complete bank file did not close")
    fields(view["statement"],{"closing":int,"statement":str})
    if received[len(pages)-1]!=line.request("ledger","bank-message",pages[-1]):
        raise CandidateFailure("retry changed the original receipt for a pending page")
    return view,{"arrival":[len(pages),*range(1,len(pages))],"message_receipts":[received[i]["message"] for i in range(len(pages))],
                 "first_reported_missing":received[len(pages)-1]["file"]["missing_through_highest"],
                 "closing":view["statement"]}
