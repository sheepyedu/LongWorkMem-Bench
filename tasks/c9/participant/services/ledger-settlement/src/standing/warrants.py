import json
from correspondence.advice import digest,integer,label,packed
from platform_runtime.httpd import Conflict
from .civil import moment
from .instruments import select


def bind(db, reservation, replay=False):
    advice=reservation.get("advance_advice")
    standing=reservation.get("standing")
    if advice is not None:
        label(advice,"advance advice number")
        if standing is None:
            raise Conflict("a cash-backed draw requires a standing instruction")
    ticket=reservation["ticket"]
    known=db.execute("SELECT series,committed FROM standing_warrant WHERE ticket=?",(ticket,)).fetchone()
    if standing is None:
        if known:raise Conflict("retry dropped the original standing instruction")
        return
    if not isinstance(standing,dict):
        raise ValueError("standing instruction must identify series and commitment")
    name=label(standing["series"],"series")
    committed=standing["committed"];moment(committed)
    if known:
        if (known["series"],known["committed"])!=(name,committed):
            raise Conflict("retry changed standing terms")
        booked=db.execute("SELECT number FROM advance_draw WHERE ticket=?",(ticket,)).fetchone()
        if (booked[0] if booked else None)!=advice:
            raise Conflict("retry changed the collateral allocation")
        return
    if replay:raise Conflict("an existing manual reservation cannot acquire new standing terms")
    terms,fingerprint=select(db,name,committed,reservation["merchant"],reservation["pool"])
    if advice is not None:
        draw_advance(db,advice,reservation,name,committed)
    elif terms.advance is not None:
        raise Conflict("the executed facility requires cash backing")
    cut=terms.calendar.due(committed)
    operation="calendar/"+digest([ticket,fingerprint,committed,cut["due"]])[:32]
    db.execute("INSERT INTO standing_warrant VALUES(?,?,?,?,?,?,?,?,?)",
               (ticket,name,terms.revision,committed,cut["due"],cut["business_day"],fingerprint,operation,0))


def lookup(store,request):
    row=store.connect().execute("""
        SELECT w.*,a.units,a.pool,a.merchant,a.closed,t.body AS terms
        FROM standing_warrant w JOIN allocations a ON a.ticket=w.ticket
        JOIN standing_terms t ON w.series=t.series AND w.revision=t.revision WHERE w.ticket=?""",
        (label(request["ticket"],"ticket"),)).fetchone()
    if row is None:raise ValueError("unknown scheduled warrant")
    import json
    answer=dict(row)
    answer["terms"]=json.loads(answer["terms"])
    answer["closed"]=bool(answer["closed"])
    draw=store.connect().execute("SELECT number,units FROM advance_draw WHERE ticket=?",(row["ticket"],)).fetchone()
    if draw is not None:
        answer["advance_advice"]=draw["number"]
        answer["drawn_units"]=draw["units"]
    return answer


def due_page(db, series, at, after, limit):
    if after is not None:
        if not isinstance(after,dict):raise ValueError("invalid worklist cursor")
        stamp=integer(after["due"],"due cursor",0,253402300799)
        key=label(after["ticket"],"ticket cursor")
    else:
        stamp=-1;key=""
    rows=db.execute("""
        SELECT w.ticket,w.operation,w.due,w.revision,a.units,a.merchant FROM standing_warrant w
        JOIN allocations a ON a.ticket=w.ticket WHERE w.series=? AND w.completed=0 AND w.due<=?
        AND (w.due>? OR (w.due=? AND w.ticket>?))
        ORDER BY w.due,w.ticket LIMIT ?""",(series,at,stamp,stamp,key,limit+1)).fetchall()
    visible=[dict(r) for r in rows[:limit]]
    following={"due":visible[-1]["due"],"ticket":visible[-1]["ticket"]} if len(rows)>limit else None
    return {"items":visible,"next":following}


def worklist(store,request):
    at=request["at"];moment(at)
    return due_page(store.connect(),label(request["series"],"series"),at,request.get("after"),
                    integer(request.get("limit",100),"page size",1,512))


def advance_issue(store, request):
    from correspondence.register import header,read_pages
    pool=label(request["pool"],"float")
    merchant=label(request["merchant"],"beneficiary")
    series=label(request["series"],"facility")
    document=label(request["document"],"bank statement")
    number=label(request["number"],"advice number")
    issued=request["at"]
    moment(issued)
    with store.write() as db:
        prior=db.execute("SELECT * FROM advance_advice WHERE number=?",(number,)).fetchone()
        if prior is not None:
            if (prior["pool"],prior["merchant"],prior["series"],prior["document"],prior["issued"])!=(
                    pool,merchant,series,document,issued):
                raise Conflict("advice was already issued on different terms")
            return json.loads(prior["original"])
        pledge=db.execute("SELECT number FROM advance_advice WHERE merchant=? AND document=?",
                          (merchant,document)).fetchone()
        if pledge:
            raise Conflict("this customer's statement has already been pledged")
        terms,endorsement=select(db,series,issued,merchant,pool)
        if terms.advance is None:
            raise Conflict("the facility carries no cash schedule")
        filed=header(db,document)["result"]
        if filed is None:
            raise Conflict("the correspondent has not closed this statement")
        close=json.loads(filed)
        if close.get("balanced") is not True or close.get("exception_count")!=0:
            raise Conflict("the collateral statement has unresolved cash differences")
        sources=[]
        inflow=returns=0
        for (page,item),entry in read_pages(db,document):
            if entry["customer"] != merchant:
                continue
            amount=entry["proceeds"]
            inflow+=max(amount,0)
            returns+=max(-amount,0)
            sources.append((page,item,entry["receipt_key"],amount))
        if not sources:
            raise Conflict("there is no signed cash for this customer in the statement")
        amount=terms.advance.cover(inflow,returns)
        body={"number":number,"pool":pool,"merchant":merchant,"series":series,"revision":terms.revision,
              "document":document,"issued":issued,"terms_seal":endorsement,"advance":terms.advance.document(),
              "settlement_seal":close["reconciliation_id"],"receipts":len(sources),
              "sources_seal":digest(sources),**amount}
        body["seal"]=digest(body)
        db.execute("INSERT INTO advance_advice VALUES(?,?,?,?,?,?,?,?)",
                   (number,series,pool,merchant,document,issued,amount["ceiling"],packed(body)))
        db.executemany("INSERT INTO advance_source VALUES(?,?,?,?,?)",[(number,*s) for s in sources])
    return body


def draw_advance(db, number, reservation, series, committed):
    source=db.execute("SELECT * FROM advance_advice WHERE number=?",(number,)).fetchone()
    if source is None:
        raise Conflict("unissued collateral")
    if (source["pool"],source["merchant"],source["series"])!=(reservation["pool"],reservation["merchant"],series):
        raise Conflict("cash is pledged to a different account or facility")
    if committed<source["issued"]:
        raise Conflict("warrant predates the supporting advice")
    used=db.execute("SELECT COALESCE(SUM(units),0) FROM advance_draw WHERE number=?",(number,)).fetchone()[0]
    units=reservation["units"]
    if used+units>source["ceiling"]:
        raise Conflict("signed cash already assigned to a prior draw")
    db.execute("INSERT INTO advance_draw VALUES(?,?,?)",(reservation["ticket"],number,units))


def advance_position(store,request):
    number=label(request["number"],"advice number")
    db=store.connect()
    db.execute("BEGIN")
    try:
        row=db.execute("SELECT original,ceiling FROM advance_advice WHERE number=?",(number,)).fetchone()
        if row is None:
            raise ValueError("unknown advice number")
        totals=db.execute("""
            SELECT COALESCE(SUM(d.units),0) AS assigned,
                   COALESCE(SUM(CASE WHEN a.closed=0 THEN d.units ELSE 0 END),0) AS in_use
            FROM advance_draw d JOIN allocations a USING(ticket) WHERE number=?
        """,(number,)).fetchone()
        return {"original":json.loads(row["original"]),"assigned_units":totals["assigned"],
                "still_outstanding":totals["in_use"],"unassigned_units":row["ceiling"]-totals["assigned"]}
    finally:
        db.rollback()


def advance_sources(store,request):
    number=label(request["number"],"advice number")
    limit=integer(request.get("limit",100),"page size",1,256)
    marker=request.get("after")
    if marker is None:
        page=item=0
    else:
        if not isinstance(marker,dict):
            raise ValueError("expected an advice bookmark")
        page=integer(marker.get("page"),"original page",1,128)
        item=integer(marker.get("item"),"original line",1,256)
    db=store.connect()
    if db.execute("SELECT 1 FROM advance_advice WHERE number=?",(number,)).fetchone() is None:
        raise ValueError("unknown advice number")
    rows=db.execute("""
        SELECT page,item,receipt,proceeds FROM advance_source
        WHERE number=? AND (page,item)>(?,?) ORDER BY page,item LIMIT ?
    """,(number,page,item,limit+1)).fetchall()
    following=None
    if len(rows)>limit:
        following={"page":rows[limit-1]["page"],"item":rows[limit-1]["item"]}
    return {"number":number,"entries":[dict(row) for row in rows[:limit]],"next":following}
