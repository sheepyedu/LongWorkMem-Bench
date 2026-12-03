"""Conserve signed cash through split payments, bulk remittances and returned checks."""
from dataclasses import dataclass
import json
from correspondence.advice import integer,label


from .remittance_balance import Balance, Unmatched, open_balance
from .returned_shares import apportion_return


def explicit(db, route, currency, amount, choices):
    if not isinstance(choices,list) or not choices:
        raise ValueError("provide one or more remittance allocations")
    rows={}
    for item in choices:
        ref=label(item["reference"],"remittance reference")
        part=integer(item["amount"],"allocated amount",-(10**15),10**15)
        if ref in rows:
            raise ValueError("a remittance may appear only once per allocation")
        balance=open_balance(db,ref,route,currency)
        if not balance.accepts(part):
            raise Unmatched("outside-outstanding-balance",[ref])
        if (amount>0)!=(part>0):
            raise Unmatched("opposed-bank-direction",[ref])
        rows[ref]=part
    if sum(rows.values())!=amount:
        raise Unmatched("allocation-total-differs",rows)
    return rows


def returned(db, route, entry, amount, advice=None):
    row=db.execute("SELECT kind,body FROM bank_line WHERE route=? AND entry=?",(route,entry)).fetchone()
    if not row:raise Unmatched("original-bank-entry-missing")
    if row["kind"]!="payment":raise Unmatched("original-entry-is-not-a-payment")
    decision=db.execute("SELECT id FROM bank_decision WHERE route=? AND entry=?",(route,entry)).fetchone()
    if not decision:raise Unmatched("original-entry-unmatched")
    amounts={r[0]:r[1] for r in db.execute("SELECT reference,amount FROM bank_allocation WHERE decision=?",(decision["id"],))}
    gross=json.loads(row["body"])["amount"]
    if not amounts or sum(amounts.values())!=gross:
        raise Unmatched("original-allocation-unavailable")
    outstanding=dict(amounts)
    prior=db.execute("SELECT a.reference,sum(a.amount) FROM bank_allocation a "
                     "JOIN bank_decision d ON a.decision=d.id WHERE d.route=? AND d.reversed_entry=? "
                     "GROUP BY a.reference",(route,entry))
    for reference,credited in prior:
        if reference not in outstanding:
            raise Unmatched("prior-return-does-not-name-original-transfer",[reference])
        outstanding[reference]+=credited
    return apportion_return(outstanding,amount,advice)
