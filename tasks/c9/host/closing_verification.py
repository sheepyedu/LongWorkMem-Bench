"""Reconcile the external close against independent, unrounded accounting positions."""
from .flow import journal_rows
from .oracle import settle,partner_receipt
from .protocol import fields,CandidateFailure


def ledger_close(line, expected):
    handled=set()
    positions=[]
    errors=0
    for row in journal_rows(line,len(expected)+256):
        fields(row,{"cohort":str,"region":str,"kind":str,"effective_at":int})
        positions.append(row["position"])
        key=row["journal_ref"]
        if key in handled or key not in expected:
            errors+=1
            continue
        handled.add(key)
        order=expected[key]
        price=settle(order)
        actual=(row["cohort"],row["region"],row["kind"],row["source_position"],row["effective_at"],
                row["gross_atoms"],row["fee_atoms"])
        correct=(order["merchant_id"],order["market"],order["action"],order["merchant_sequence"],
                 order["ingress_ts"],price.cleared,price.fee)
        errors+=actual!=correct
    return positions,errors+len(expected.keys()-handled)


def verify_day(line, expected, records):
    positions,errors=ledger_close(line,expected)
    if errors or len(positions)!=len(expected) or not positions:
        return {"journal_divergences":errors,"postings":len(positions)}
    if len(records)!=len(expected):
        return {"external_vouchers":len(records),"postings":len(positions)}
    file={"document":"EOD/clearing-desk/48"}
    pages=[records[index:index+200] for index in range(0,len(records),200)]
    line.request("ledger","correspondent-open",{**file,"first_position":positions[0],
                 "last_position":positions[-1],"pages":len(pages)})
    for index in range(len(pages)-1,-1,-1):
        line.request("ledger","correspondent-page",{**file,"page":index+1,"entries":pages[index]})
    closing=line.request("ledger","correspondent-close",file)
    fields(closing,{"matched":int,"checked":int,"exception_count":int,"balanced":bool,"cash_difference":dict})
    deltas=closing["cash_difference"]
    fields(deltas,{"principal":int,"commission":int,"proceeds":int})
    return [closing["matched"],closing["checked"],closing["exception_count"],closing["balanced"],deltas]


def validate_recovery(line,expected,status):
    dropped=set(status["dropped"])
    recovered=set(status["recovered"])
    if not dropped or dropped!=recovered:return False
    candidates={partner_receipt(order["merchant_id"],key):key for key,order in expected.items()}
    for receipt in dropped:
        key=candidates.get(receipt)
        if key is None:return False
        durable=line.request("ledger","receipt",{"journal_ref":key})
        if not durable["signed"] or durable.get("receipt")!=receipt:return False
    return True
