"""Normalize one prior-day account update, validating both the bank's controls and its cash economics."""
from dataclasses import dataclass
from .records import amount, calendar, identifier


from .account_controls import Summary


def narrative(reader, raw):
    fields=[raw]
    while reader.next_code()=="88":
        fields.extend(reader.read("88").fields)
    terms={}
    refs=[]
    for field in fields:
        for item in field.split(";"):
            k,sep,v=item.partition("=")
            if not sep:
                raise ValueError("missing bank narrative qualifier")
            if k=="REF":
                refs.append(identifier(v))
            elif k in ("VAL","REV") and k not in terms:
                terms[k]=v
            else:
                raise ValueError("unrecognized or duplicate advice qualifier")
    if len(set(refs))!=len(refs):
        raise ValueError("bank advice repeated a customer reference")
    return terms,refs


def movement(reader, dated, century):
    rec=reader.read("16")
    code, raw, funds, bank_id, customer_id, note=rec.width(6)
    units=amount(raw)
    if units==0 or funds not in ("","Z") or code not in ("195","495","698"):
        raise ValueError("unsupported transfer on activity account")
    terms,refs=narrative(reader,note)
    if customer_id:
        first=identifier(customer_id)
        if first in refs:
            raise ValueError("reference occurs in both transfer header and narrative")
        refs.insert(0,first)
    booked_amount = -units if code=="195" else units
    value_date = calendar(terms["VAL"],century) if "VAL" in terms else dated
    reverses = identifier(terms["REV"]) if "REV" in terms else None
    if code=="698" and (refs or reverses):
        raise ValueError("cash fee unexpectedly identifies a commercial instruction")
    if reverses and refs:
        raise ValueError("returned movement must identify its original bank entry")
    return {"kind":"charge" if code=="698" else "return" if reverses else "payment",
            "entry":identifier(bank_id),"booked":dated,"value_date":value_date,"references":refs,
            "reverses":reverses,"amount":booked_amount}


def account(reader, dated, currency, century, cover):
    start=reader.read("03")
    if len(start.fields)<2:
        raise ValueError("missing bank account information")
    code,unit,*parts=start.fields
    route=identifier(code)
    if (unit or currency)!="EUR":
        raise ValueError("activity account must use EUR minor units")
    key=(route,dated)
    if key not in cover:
        raise ValueError("no unused statement number on the remittance cover for this account and date")
    number=cover.pop(key)
    while reader.next_code()=="88":
        parts.extend(reader.read("88").fields)
    summary=Summary.decode(parts)
    running=summary.opening
    entries=[]
    debit=credit=nd=nc=0
    while reader.next_code()=="16":
        row=movement(reader,dated,century)
        value=row["amount"]
        if value>0:
            debit+=value
            nd+=1
        else:
            credit-=value
            nc+=1
        running-=value
        row["balance"]=running
        entries.append(row)
    tail=reader.read("49")
    total,count=tail.width(2)
    summary.verify(debit,credit,nd,nc)
    expected=summary.control+debit+credit
    if amount(total,signed=True)!=expected or amount(count)!=tail.ordinal-start.ordinal+1:
        raise ValueError("account trailer control or physical line count differs")
    return expected,{"route":route,"currency":"EUR","number":number,"from":dated,"through":dated,
                     "opening":summary.opening,"closing":summary.closing,"lines":entries}
