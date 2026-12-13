import json
from correspondence.advice import digest, packed


def source(db, number):
    row=db.execute("SELECT * FROM bank_statement WHERE number=?",(number,)).fetchone()
    if not row:raise ValueError("unknown bank statement")
    return row


def decision(db, route, entry):
    row=db.execute("SELECT body FROM bank_decision WHERE route=? AND entry=?",(route,entry)).fetchone()
    return json.loads(row["body"]) if row else None


def commit(db, stmt, line, rows, authority, proof):
    route=stmt["route"]
    answer={"entry":line["entry"],"statement":stmt["number"],"amount":line["amount"],
            "kind":line["kind"],"authority":authority,"proof":proof,
            "allocations":[{"reference":ref,"amount":v} for ref,v in sorted(rows.items())]}
    key=digest(answer)
    answer["decision_id"]=key
    db.execute("INSERT INTO bank_decision VALUES(?,?,?,?,?,?)",
               (key,route,line["entry"],line.get("reverses"),authority,packed(answer)))
    db.executemany("INSERT INTO bank_allocation VALUES(?,?,?)",[(key,ref,n) for ref,n in rows.items()])
    return answer
