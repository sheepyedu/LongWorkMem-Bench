"""Snapshot the cash position using statement-bounded allocations and issued releases."""
from collections import defaultdict
import json
from correspondence.advice import digest, label, packed
from platform_runtime.httpd import Conflict
from .clearance import source


def open_items(db, route, currency, through):
    # A later return may reverse today's payment. The signed position remains
    # expressed with this statement's original booking horizon.
    rows = db.execute("""
        SELECT p.reference,p.amount,p.due,p.body,
               coalesce((SELECT sum(a.amount) FROM bank_allocation a
                   JOIN bank_decision d ON d.id=a.decision
                   JOIN bank_line l ON l.route=d.route AND l.entry=d.entry
                   JOIN bank_statement s ON s.number=l.statement
                   WHERE a.reference=p.reference AND s.period_end<=?),0) AS paid
        FROM bank_payment p JOIN bank_release r ON r.document=p.document
        WHERE p.route=? AND p.currency=? AND r.cutoff<=?
        ORDER BY p.due,p.reference""",(through,route,currency,through))
    result=[]
    for row in rows:
        unpaid=row["amount"]-row["paid"]
        if unpaid:
            doc=json.loads(row["body"])
            result.append({"reference":row["reference"],"merchant":doc["owner"],"due":row["due"],
                           "market":doc["market"],"face":row["amount"],"cash":row["paid"],"open":unpaid})
    return result


def position(store, request):
    statement=label(request["statement"],"statement number")
    with store.write() as db:
        stmt=source(db,statement)
        old=db.execute("SELECT body FROM bank_close WHERE statement=?",(statement,)).fetchone()
        if old:return json.loads(old["body"])
        if stmt["previous"] is not None:
            predecessor=db.execute("SELECT proof FROM bank_close WHERE statement=?",(stmt["previous"],)).fetchone()
            if not predecessor:raise Conflict("preceding statement has not been closed")
            prior=predecessor["proof"]
        else:
            prior=None
        totals=defaultdict(int)
        proofs=[]
        for row in db.execute("""
              SELECT l.entry,l.kind,d.body FROM bank_line l LEFT JOIN bank_decision d
              ON d.route=l.route AND d.entry=l.entry WHERE l.statement=? ORDER BY l.ordinal""",(statement,)):
            if row["body"] is None:raise Conflict("statement still contains unmatched entries")
            record=json.loads(row["body"])
            totals[row["kind"]]+=record["amount"]
            proofs.append(record["decision_id"])
        if stmt["opening"]-sum(totals.values())!=stmt["closing"]:
            raise Conflict("cash position is irreconcilable to the bank")
        outstanding=open_items(db,stmt["route"],stmt["currency"],stmt["period_end"])
        body={"statement":statement,"currency":stmt["currency"],"route":stmt["route"],
              "opening":stmt["opening"],"closing":stmt["closing"],"through":stmt["period_end"],
              "class_totals":dict(totals),"decisions":proofs,"open_items":outstanding,
              "previous_close":prior,"bank_digest":stmt["digest"]}
        proof=digest(body);body["proof"]=proof
        db.execute("INSERT INTO bank_close VALUES(?,?,?)",(statement,proof,packed(body)))
        return body


def trace(store, request):
    reference=label(request["reference"],"payment reference")
    db=store.connect()
    row=db.execute("SELECT body FROM bank_payment WHERE reference=?",(reference,)).fetchone()
    if not row:raise ValueError("unknown remittance")
    payment=json.loads(row["body"])
    cash=[]
    for leg in db.execute("""
          SELECT a.amount,d.entry,l.statement,s.period_end,d.authority,d.id
          FROM bank_allocation a JOIN bank_decision d ON d.id=a.decision
          JOIN bank_line l ON l.route=d.route AND l.entry=d.entry
          JOIN bank_statement s ON s.number=l.statement
          WHERE a.reference=? ORDER BY s.period_end,l.ordinal""",(reference,)):
        cash.append(dict(leg))
    return {"instruction":payment,"entries":cash,"outstanding":payment["amount"]-sum(r["amount"] for r in cash)}
