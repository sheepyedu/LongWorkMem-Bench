"""Signed support extracts retain the original read horizon and transfer evidence."""
import json
from platform_runtime.httpd import Conflict
from .movements import scan
from .scope import Boundary,File,signature,text
from .timeline import collect


from .customer_positions import CLOSE_FIELDS, _indexed, turnover

def issue(store,request):
    name=text(request["extract"],"extract id");case=File.read(request)
    criteria={k:request.get(k) for k in ("merchant","booking","through_receipt","committed_through","received_through")}
    fingerprint=signature(criteria)
    with store.write() as db:
        old=db.execute("SELECT criteria,body FROM case_extract WHERE identifier=?",(name,)).fetchone()
        if old:
            if old["criteria"]!=fingerprint:raise Conflict("extract already issued at another scope")
            return json.loads(old["body"])
        cut=Boundary.read(db,request)
        evidence=collect(db,case,cut)
        body={"extract":name,"merchant":case.merchant,"booking":case.booking,"boundary":cut.export(),"as_known":evidence}
        body["seal"]=signature(body)
        db.execute("INSERT INTO case_extract VALUES(?,?,?,?,?)",
                   (name,case.merchant,case.booking,fingerprint,json.dumps(body,sort_keys=True,separators=(",",":"))))
        return body


def compare(store,request):
    name=text(request["extract"],"extract id")
    db=store.connect()
    db.execute("BEGIN")
    try:
        previous=db.execute("SELECT body FROM case_extract WHERE identifier=?",(name,)).fetchone()
        if previous is None:raise ValueError("unknown support extract")
        old=json.loads(previous["body"]);case=File.read(old)
        saved=old["boundary"];cut=Boundary.read(db,saved)
        replay=collect(db,case,cut)
        present=Boundary.read(db,request)
        now=collect(db,case,present)
        additional=[v.summary() for v in scan(db,case,present)
                    if v.accepted>cut.receipt or not cut.admits(v.booked_at,v.received_at)]
        return {"extract":name,"seal":old["seal"],"reproduced":replay==old["as_known"],
                "previous_phase":old["as_known"]["phase"],"present_phase":now["phase"],
                "net_change":now["net_atoms"]-old["as_known"]["net_atoms"],
                "additional_events":additional}
    finally:db.rollback()


def portfolio_close(store, request):
    from .scope import ordinal
    number = text(request["certificate"], "certificate")
    opening = ordinal(request["after_receipt"], "prior close receipt")
    nominated = request.get("through_receipt")
    if "through_receipt" in request:
        ordinal(nominated, "final close receipt")
    definition = signature([opening, nominated])
    with store.write() as db:
        found = db.execute(
            "SELECT definition,body FROM portfolio_close WHERE number=?", (number,)
        ).fetchone()
        if found is not None:
            if definition != found["definition"]:
                raise Conflict("certificate already filed for another interval")
            return json.loads(found["body"])
        closing = Boundary.read(db, request).receipt
        if closing < opening:
            raise ValueError("final receipt precedes the prior close")
        db.execute("INSERT INTO portfolio_close(number,definition) VALUES(?,?)", (number, definition))
        totals = {}
        chain = signature({"certificate": number, "after_receipt": opening, "through_receipt": closing})
        count = 0
        for count, line in enumerate(turnover(db, opening, closing), 1):
            chain = signature([chain, count, line])
            db.execute("INSERT INTO portfolio_line VALUES(?,?,?,?)",
                       (number, count, json.dumps(line, separators=(",", ":")), chain))
            key = (line["currency"], line["market"])
            cell = totals.setdefault(key, dict.fromkeys(CLOSE_FIELDS, 0))
            for field in CLOSE_FIELDS:
                cell[field] += line["movement"][field]
        statement = {"certificate": number, "after_receipt": opening, "through_receipt": closing,
                     "lines": count, "last_line_seal": chain,
                     "turnover": [{"currency": currency, "market": market, **totals[currency, market]}
                                  for currency, market in sorted(totals)]}
        statement["seal"] = signature(statement)
        db.execute("UPDATE portfolio_close SET body=? WHERE number=?",
                   (json.dumps(statement, separators=(",", ":")), number))
        return statement


def portfolio_lines(store, request):
    from .scope import ordinal
    number = text(request["certificate"], "certificate")
    limit = ordinal(request.get("limit", 64), "page length")
    after = ordinal(request.get("after", 0), "last delivered line")
    if not 1 <= limit <= 256:
        raise ValueError("page length must be from one to 256")
    db = store.connect()
    header = db.execute("SELECT body FROM portfolio_close WHERE number=?", (number,)).fetchone()
    if header is None:
        raise ValueError("unknown book close")
    certificate = json.loads(header["body"])
    if after > certificate["lines"]:
        raise ValueError("start is beyond the last line")
    rows = db.execute(
        """SELECT sequence,body,seal FROM portfolio_line
           WHERE number=? AND sequence>? ORDER BY sequence LIMIT ?""",
        (number, after, limit),
    )
    lines = [{"sequence": r["sequence"], "content": json.loads(r["body"]), "seal": r["seal"]} for r in rows]
    last = lines[-1]["sequence"] if lines else after
    return {"certificate": number, "certificate_seal": certificate["seal"], "lines": lines,
            "next": last if last < certificate["lines"] else None}
