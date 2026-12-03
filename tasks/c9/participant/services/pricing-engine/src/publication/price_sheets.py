"""The cashier keeps the schedule that was actually on file when an opinion was issued."""
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import re

from platform_runtime.httpd import Conflict
from .terms import integral, pack, stamp, text


from .sheet_scope import seal, digest_field, scope, scopes
from .schedule_terms import Clause, Schedule, schedule


def describe(db,pairs,cut):
    summary=[]
    for pair in pairs:
        book=schedule(db,pair,cut)
        if not book.clauses:
            raise ValueError("no price schedule has been filed for this pair")
        summary.append({"band":pair[0],"currency":pair[1],"terms":len(book.clauses),
                        "first":book.marks[0],"last":book.marks[-1],
                        "basis_seal":seal([term.document() for term in book.clauses])})
    return summary


def issue(store,request):
    desk=text(request["desk"],"issuing office")
    name=text(request["folio"],"sheet number")
    previous=request.get("predecessor")
    if previous is not None:
        previous=digest_field(previous)
    pairs=scopes(request["subscriptions"])
    subscribed=[{"band":b,"currency":c} for b,c in pairs]
    instruction=pack({"desk":desk,"predecessor":previous,"subscriptions":subscribed})
    with store.write() as db:
        old=db.execute("SELECT specification,cover FROM price_sheet WHERE folio=?",(name,)).fetchone()
        if old:
            if old["specification"]!=instruction:
                raise Conflict("the original sheet was issued on different instructions")
            return json.loads(old["cover"])
        last=db.execute("SELECT seal,specification FROM price_sheet WHERE desk=? ORDER BY rowid DESC LIMIT 1",(desk,)).fetchone()
        if previous!=(last["seal"] if last else None):
            raise Conflict("the office has already issued a different successor")
        if last and json.loads(last["specification"])["subscriptions"]!=subscribed:
            raise Conflict("a new subscription requires its own sheet series")
        cut=db.execute("SELECT coalesce(max(serial),0) FROM sheet_term").fetchone()[0]
        lines=describe(db,pairs,cut)
        cover={"desk":desk,"folio":name,"predecessor":previous,"through":cut,"bands":lines}
        covered={**cover,"seal":seal(cover)}
        db.execute("INSERT INTO price_sheet VALUES(?,?,?,?,?,?,?)",
                   (name,desk,previous,instruction,cut,covered["seal"],pack(covered)))
        return covered


def recorded(db,identity):
    row=db.execute("SELECT cover FROM price_sheet WHERE seal=?",(digest_field(identity),)).fetchone()
    if row is None:
        raise ValueError("unrecognized price sheet")
    cover=json.loads(row["cover"])
    signature=cover.pop("seal")
    if signature!=identity or seal(cover)!=identity:
        raise Conflict("original cashier's sheet differs from its seal")
    return {**cover,"seal":signature}


def certified_book(db,cover,pair):
    entry=next((b for b in cover["bands"] if (b["band"],b["currency"])==pair),None)
    if entry is None:
        raise ValueError("that counter is outside the sheet subscription")
    book=schedule(db,pair,cover["through"])
    if entry["basis_seal"]!=seal([r.document() for r in book.clauses]):
        raise Conflict("archived clauses disagree with the cashier's signed register")
    return book


def money_request(data):
    units=integral(data["units"],"notional in minor units",0,2**63-1)
    commission=data.get("commission_bps")
    if commission is not None:
        commission=integral(commission,"commission election",0,10000)
    return units,commission


def opinion(store,request):
    pair=scope(request)
    when=stamp(request["committed_at"])
    units,election=money_request(request)
    db=store.connect()
    db.execute("BEGIN")
    try:
        cover=recorded(db,request["sheet"])
        book=certified_book(db,cover,pair)
        clause=book.at(when)
        if clause is None:
            raise ValueError("the instruction predates the first known clause")
        return {"sheet":cover["seal"],"band":pair[0],"currency":pair[1],"committed_at":when,"units":units,
                "election":election,"terms":clause.document(),"until":book.following(when),
                "amounts":clause.value(units,election)}
    finally:
        db.rollback()


def revision_between(before,after,units,election):
    left=before.document() if before else None
    right=after.document() if after else None
    earlier=before.value(units,election) if before else None
    later=after.value(units,election) if after else None
    causes=[]
    difference=None
    if before is None or after is None:
        causes.append("coverage")
    else:
        if before.basis_points!=after.basis_points:
            causes.append("commission")
        if Fraction(before.numerator,before.denominator)!=Fraction(after.numerator,after.denominator):
            causes.append("exchange")
        if before.authority!=after.authority:
            causes.append("authority")
        if before.effective!=after.effective:
            causes.append("effective opening")
        difference={field:later[field]-v for field,v in earlier.items()}
    return {"earlier":left,"later":right,"causes":causes,"earlier_value":earlier,"later_value":later,"change":difference}


def related_covers(db, first, last):
    earlier=recorded(db,first)
    later=recorded(db,last)
    ancestry=db.execute("""WITH RECURSIVE chain(seal,predecessor) AS (
          SELECT seal,predecessor FROM price_sheet WHERE seal=?
          UNION ALL SELECT p.seal,p.predecessor FROM price_sheet p JOIN chain c ON p.seal=c.predecessor)
          SELECT 1 FROM chain WHERE seal=? LIMIT 1""",(later["seal"],earlier["seal"])).fetchone()
    if earlier["desk"]!=later["desk"] or not ancestry:
        raise ValueError("a comparison requires ordered sheets from the same office")
    return earlier,later


def comparison(store,request):
    pair=scope(request)
    first,until=stamp(request["from"]),stamp(request["until"])
    if until<=first:
        raise ValueError("empty commercial comparison period")
    units,election=money_request(request)
    db=store.connect()
    db.execute("BEGIN")
    try:
        earlier,later=related_covers(db,request["earlier"],request["later"])
        left=certified_book(db,earlier,pair)
        right=certified_book(db,later,pair)
        marks=sorted({first,until,*left.inside(first,until),*right.inside(first,until)})
        periods=[]
        for start,end in zip(marks,marks[1:]):
            old,new=left.at(start),right.at(start)
            if old!=new:
                periods.append({"from":start,"until":end,**revision_between(old,new,units,election)})
        return {"earlier":earlier["seal"],"later":later["seal"],"differences":periods,"change_seal":seal(periods)}
    finally:
        db.rollback()


ROUTES={"/v1/issue-price-sheet":issue,"/v1/sheet-opinion":opinion,"/v1/compare-price-sheets":comparison}
