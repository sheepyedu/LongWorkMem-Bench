"""Execute and sign the office election at the filed statement's original value date."""
from collections import Counter
from dataclasses import asdict
import json

from bankbook.calendar import day
from correspondence.advice import digest, label, packed
from platform_runtime.httpd import Conflict
from .network import Network
from .open_items import read_document, Sides, eligible, tender_order
from .treaties import edition, Route


def apportion(items, permissions):
    accounts = Sides(items)
    network = Network()
    start, end = ("book", "left"), ("book", "right")
    amounts_due = {p: sum(x.remaining for x in entries) for p, entries in accounts.debits.items()}
    amounts_held = {p: sum(x.remaining for x in entries) for p, entries in accounts.credits.items()}
    for party, face in sorted(amounts_due.items()):
        network.connect(start, ("debit",party), face, 0)
    for party, face in sorted(amounts_held.items()):
        network.connect(("credit",party), end, face, 0)
    routes = []
    # An office can always offset the credit and debit of the same legal
    # counterparty in the same market and protocol edition. All other matches
    # need an executed instruction, even when the display names are similar.
    for party in sorted(amounts_due.keys() & amounts_held.keys()):
        edge = network.connect(("debit",party), ("credit",party), min(amounts_due[party],amounts_held[party]), 0)
        routes.append((party, party, "own-book", edge))
    for permit in sorted(permissions):
        borrower, creditor = permit.borrower, permit.creditor
        if borrower not in amounts_due or creditor not in amounts_held:continue
        face = min(permit.limit, amounts_due[borrower], amounts_held[creditor])
        edge = network.connect(("debit",borrower), ("credit",creditor), face, permit.priority+1)
        routes.append((borrower, creditor, permit.instruction, edge))
    offset, expense = network.settle(start, end)
    matches = []
    debited, credited = Counter(), Counter()
    for debtor, beneficiary, instruction, edge in routes:
        amount = edge.original-edge.residual
        if amount:
            matches.extend(accounts.match(debtor, beneficiary, amount, instruction))
            debited[debtor] += amount
            credited[beneficiary] += amount
    residual = accounts.remaining()
    if sum(abs(v) for v in residual.values()) != sum(abs(v.due) for v in items) - 2*offset:
        raise ArithmeticError("netting did not reduce both sides of each matched claim")
    if sum(residual.values()) != sum(x.due for x in items):
        raise ArithmeticError("net cash across the clearing file changed")
    parties = []
    for party in sorted(accounts.balances):
        receiving = amounts_held.get(party,0)-credited[party]
        paying = amounts_due.get(party,0)-debited[party]
        parties.append({**asdict(party), "gross_due": amounts_due.get(party,0), "gross_receivable": amounts_held.get(party,0),
                        "offset_debit":debited[party], "offset_credit":credited[party], "residual_due":paying,
                        "residual_receivable":receiving, "carried_net":accounts.balances[party]})
    return {"offset_minor":offset, "priority_cost":expense,"accounts":parties,
            "gross_cash_legs":sum(abs(v.due) for v in items),
            "remaining_cash_legs":sum(abs(v) for v in residual.values())},matches,residual


def sign(store,data):
    identifier=label(data["election"],"setoff election")
    document=label(data["document"],"statement")
    book=label(data["book"],"netting book")
    cutoff=day(data["value_date"]).isoformat()
    tender=tender_order(data)
    terms=digest([document,book,cutoff,tender])
    with store.write() as db:
        previous=db.execute("SELECT terms,summary FROM setoff_election WHERE name=?", (identifier,)).fetchone()
        if previous:
            if previous["terms"]!=terms:raise Conflict("setoff election already signed at a different scope")
            return json.loads(previous["summary"])
        consumed=db.execute("SELECT name FROM setoff_election WHERE document=?", (document,)).fetchone()
        if consumed:raise Conflict("a second election cannot offset the same cash statement")
        witness,items=read_document(db,document)
        authority,agreement=edition(db,book,cutoff)
        totals,matches,residual=apportion(eligible(items,tender),[Route.read(row) for row in agreement["routes"]])
        entries=[]
        for m in matches:
            entries.append({"kind":"setoff",**m})
        for key,left in sorted(residual.items()):
            entries.append({"kind":"remainder","voucher":key,"amount":left})
        result={"tender":tender,"election":identifier,"document":document,"statement_receipt":witness,"value_date":cutoff,
                "book":book,"edition":agreement["revision"],"authority":authority,"amounts":totals,
                "entries":len(entries),"detail_seal":digest(entries)}
        result["seal"]=digest(result)
        db.execute("INSERT INTO setoff_election VALUES(?,?,?,?,?)",(identifier,document,terms,authority,packed(result)))
        db.executemany("INSERT INTO setoff_entry VALUES(?,?,?)",
                       ((identifier,i,packed(row)) for i,row in enumerate(entries,1)))
        return result
