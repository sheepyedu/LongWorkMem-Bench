"""Map external cash directions, booking status and remittance details to bank lines."""
from .amounts import booking_date,cash,direction


def references(reader, node, currency, indicator):
    values=[]
    returns=[]
    amounts={}
    for transaction in reader.all(node,"NtryDtls/TxDtls"):
        key=reader.text(transaction,"Refs/EndToEndId",True)
        if key and key!="NOTPROVIDED":
            if len(key)>35:
                raise ValueError("end-to-end transfer identifier exceeds bank width")
            if key in values:
                raise ValueError("duplicate transfer identifier in a batch entry")
            values.append(key)
        detail=reader.one(transaction,"AmtDtls/TxAmt/Amt",True)
        if detail is not None:
            if not key or key=="NOTPROVIDED":
                raise ValueError("detailed transaction amount lacks a remittance identifier")
            amounts[key]=-indicator*cash(detail,currency)
        for item in reader.all(transaction,"RmtInf/Ustrd"):
            text=(item.text or "").strip()
            if text.startswith("RETURN OF "):
                returns.append(text[len("RETURN OF "):])
    if amounts and set(amounts)!=set(values):
        raise ValueError("partially detailed transfer entry")
    return values,returns,amounts


def decode(reader, node, currency, previous_balance):
    status=reader.text(node,"Sts" if reader.version=="02" else "Sts/Cd")
    if status!="BOOK":
        raise ValueError("only booked entries can change a signed statement balance")
    ref=reader.text(node,"AcctSvcrRef",True) or reader.text(node,"NtryRef")
    if len(ref)>35:raise ValueError("bank transaction reference exceeds 35 characters")
    indicator=direction(reader.text(node,"CdtDbtInd"))
    amount=-indicator*cash(reader.one(node,"Amt"),currency)
    proprietary=reader.text(node,"BkTxCd/Prtry/Cd",True)
    reversal=reader.text(node,"RvslInd",True)
    if reversal not in (None,"false","0","true","1"):
        raise ValueError("unrecognized reversal flag")
    refs,originals,amounts=references(reader,node,currency,indicator)
    kind="payment"
    old=None
    if reversal in ("true","1"):
        if len(originals)!=1 or not originals[0] or (refs and not amounts):
            raise ValueError("returned transfer requires one original bank reference")
        kind="return";old=originals[0]
    elif originals:
        raise ValueError("return narrative on an ordinary bank transfer")
    elif proprietary=="SERVICE_FEE":
        kind="charge"
    return {"entry":ref,"kind":kind,"amount":amount,"booked":booking_date(reader,node,"BookgDt"),
            "value_date":booking_date(reader,node,"ValDt"),"references":refs,"reverses":old,
            "balance":previous_balance-amount,**({"transfer_amounts":amounts} if amounts else {})}
