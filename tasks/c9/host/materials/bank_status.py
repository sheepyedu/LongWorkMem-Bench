"""Independent correspondent notices and their comparison to the bank's later cash postings."""
from datetime import date,timedelta
from xml.etree import ElementTree as ET

from ..protocol import BusinessRefusal

NS="urn:iso:std:iso:20022:tech:xsd:pain.002.001.03"


def add(node,key,value=None):
    child=ET.SubElement(node,key)
    if value is not None:
        child.text=str(value)
    return child


def amount(value):
    return f"{value//100}.{value%100:02}"


def report(file,number,at,group_state,detail=None):
    xml=ET.Element("Document",{"xmlns":NS})
    parent=add(xml,"CstmrPmtStsRpt")
    head=add(parent,"GrpHdr")
    add(head,"MsgId",number)
    add(head,"CreDtTm",at)
    add(add(head,"InitgPty"),"Nm",file["route"])
    group=add(parent,"OrgnlGrpInfAndSts")
    for name,value in (("OrgnlMsgId",file["message"]),("OrgnlMsgNmId","pain.001.001.03"),
                       ("OrgnlNbOfTxs",file["count"]),("OrgnlCtrlSum",amount(file["sum"])),("GrpSts",group_state)):
        add(group,name,value)
    if detail:
        batch,transfer,state=detail
        block=add(parent,"OrgnlPmtInfAndSts")
        add(block,"OrgnlPmtInfId",batch["batch"])
        tx=add(block,"TxInfAndSts")
        add(tx,"OrgnlEndToEndId",transfer["end_to_end"])
        add(tx,"TxSts",state)
        if state=="RJCT":
            why=add(tx,"StsRsnInf")
            add(add(why,"Rsn"),"Prtry","CUSTOMER-REVIEW")
            add(why,"AddtlInf","Receiving office reopened its opinion.")
        add(tx,"AcctSvcrRef","CB-"+number)
        money=add(add(add(tx,"OrgnlTxRef"),"Amt"),"InstdAmt",amount(transfer["amount"]))
        money.set("Ccy",file["currency"])
    return ET.tostring(xml,encoding="unicode")


def evidence(line,period,idx,cutoff,doc,route,instructions):
    name=f"OF-{idx:02}-{route}"
    file=line.request("ledger","outbound-file",{"message":name,"document":doc,"route":route})
    expected={v["reference"]:v for v in instructions if v["route"]==route and v["amount"]>0}
    actual={v["reference"]:v for b in file["batches"] for v in b["transfers"]}
    if set(actual)!=set(expected) or file["sum"]!=sum(v["amount"] for v in expected.values()):
        raise ValueError("bank file differs from the original signed credit transfers")
    for ref,row in actual.items():
        if (row["amount"],row["end_to_end"])!=(expected[ref]["amount"],expected[ref]["bank_reference"]):
            raise ValueError("bank instruction cross-reference changed")
    day=(date.fromisoformat(cutoff)+timedelta(days=1)).isoformat()
    oldest=name+"-accepted"
    partial=name+"-progress"
    late=name+"-delayed"
    done=name+"-settled"
    contrary=name+"-review"
    batch=file["batches"][0]
    transfer=batch["transfers"][0]
    key=transfer["reference"]
    def sent(ordinal,clock,group,tx):
        material=report(file,ordinal,day+"T"+clock+"Z",group,(batch,transfer,tx) if tx else None)
        receipt=line.request("ledger","bank-status-message",{"xml":material})
        if receipt!=line.request("ledger","bank-status-message",{"xml":"\n"+material+"\n"}):
            raise ValueError("retransmitted bank status acquired a new filing number")
        archive=line.request("ledger","bank-status-original",{"bank":route,"notice":ordinal})
        if archive["xml"]!=material or archive["receipt"]!=receipt:
            raise ValueError("bank could not reproduce its first received status report")
        return receipt
    def disposition(ref,until=None):
        form={"reference":ref}
        if until:form["through_notice"]=until
        return line.request("ledger","bank-status-history",form)
    sent(oldest,"07:30:00","ACCP",None)
    if any(disposition(ref)["report"]["state"]!="ACCP" for ref in actual):
        raise ValueError("batch acceptance did not apply to every original transfer")
    sent(partial,"07:55:00","PART","ACSP")
    untouched=[ref for ref in actual if ref!=key]
    if any(disposition(ref)["report"]["state"]!="ACCP" for ref in untouched):
        raise ValueError("unnamed transfer acquired a partial status")
    sent(late,"07:40:00","PART","PDNG")
    delayed=disposition(key)
    if delayed["report"]!={"state":"ACSP","source":[partial]}:
        raise ValueError("delayed report superseded a newer bank opinion")
    if disposition(key,oldest)["report"]["state"]!="ACCP":
        raise ValueError("late report entered an earlier knowledge cut")
    receipt=sent(done,"08:10:00","ACSC",None)
    if any(disposition(ref)["report"]["state"]!="ACSC" for ref in actual):
        raise ValueError("reported bank settlement missing from correspondence register")
    before={ref:line.request("ledger","payment-trace",{"reference":ref})["outstanding"] for ref in actual}
    if before!={ref:v["amount"] for ref,v in expected.items()}:
        raise ValueError("a bank status report posted money into the cash book")
    try:
        line.request("ledger","bank-status-message",{"xml":report(file,done,day+"T08:10:00Z","RJCT")})
    except BusinessRefusal:
        pass
    else:raise ValueError("amended terminal outcome reused a bank report number")
    sent(contrary,"08:20:00","PART","RJCT")
    contested=disposition(key)
    if contested["report"]!={"state":"contested","source":[done,contrary]} or disposition(key,done)["report"]["state"]!="ACSC":
        raise ValueError("conflicting terminal bank evidence was overwritten")
    return {"outbound":file["message"],"report":done,"status_seal":receipt["seal"],"disputed":key,"receivables":before,
            "trace":contested["report"]["source"]}


def paid(line,letters):
    result=[]
    for key,amount_due in sorted(letters["receivables"].items()):
        cash=line.request("ledger","payment-trace",{"reference":key})
        current=line.request("ledger","bank-status-history",{"reference":key})["report"]["state"]
        old=line.request("ledger","bank-status-history",{"reference":key,"through_notice":letters["report"]})["report"]["state"]
        expected="contested" if key==letters["disputed"] else "ACSC"
        if (old,current,cash["outstanding"])!=("ACSC",expected,0) or sum(v["amount"] for v in cash["entries"])!=amount_due:
            raise ValueError("reported disposition and actual clearing evidence do not reconcile")
        result.append((cash["instruction"]["bank_reference"],amount_due,old,current,cash["outstanding"]))
    return result
