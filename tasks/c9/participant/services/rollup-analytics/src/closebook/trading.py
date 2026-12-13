"""Treasury's fiscal close on the reporting replica, with an immutable knowledge cut."""
from bisect import bisect_right
from collections import defaultdict
from datetime import date
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from attribution.scope import name
from platform_runtime.httpd import Conflict
from .boundaries import TradingCalendar
from .measures import Measures


from .charter_registry import packed, digest, charters, terms
from .booked_population import PrefixBook, population


def filing_book(db):
    floor=db.execute("SELECT through_filing FROM filing_opening WHERE id=1").fetchone()
    if floor is None:raise Conflict("historical publication register has no opening")
    last=db.execute("SELECT coalesce(max(filing),0) FROM publication_filing").fetchone()[0]
    return floor[0],last


def accepted_cut(db,selected):
    floor,last=filing_book(db)
    if selected is None:return last
    if type(selected) is not int or selected<0:raise ValueError("invalid publication filing")
    if selected<floor:
        raise Conflict("the opening inventory does not identify the arrival order before migration")
    if selected>last:
        raise Conflict("the requested publication filing has not arrived")
    return selected


def prepare(db,scope,definition,cut):
    cal=TradingCalendar.read(definition)
    as_of=date.fromisoformat(scope["as_of_day"])
    period,windows=cal.comparisons(as_of)
    accrued,booked,evidence,count=population(db,scope,cut)
    result={}
    for key,(first,through) in windows.items():
        economic=accrued.balance(first,through)
        banking=booked.balance(first,through)
        result[key]={"from":first.isoformat(),"through":through.isoformat(),
                     "days":(through-first).days+1,"effective":economic.as_dict(),"posted":banking.as_dict(),
                     "posted_less_effective":(banking-economic).as_dict()}
    return {"calendar":definition,"through_filing":cut,"population":evidence,"entries_seen":count,
            "account":scope["account"],"markets":scope["markets"],"as_of_day":scope["as_of_day"],
            "year":period.fiscal_year,"period":period.number,"period_start":period.start.isoformat(),
            "period_close":period.through.isoformat(),"period_weeks":period.days//7,"windows":result}


def issue(store,request):
    identity=name(request["statement"])
    scope=terms(request)
    specification=packed(scope)
    with store.write() as db:
        old=db.execute("SELECT request,report FROM fiscal_issue WHERE name=?",(identity,)).fetchone()
        if old:
            if old["request"]!=specification:raise Conflict("fiscal statement was filed for different terms")
            return json.loads(old["report"])
        try:definition=charters()[scope["charter"]]
        except KeyError as exc:raise ValueError("unknown trading calendar") from exc
        cut=accepted_cut(db,scope["through_filing"])
        report={"statement":identity,**prepare(db,scope,definition,cut)}
        signed={**report,"seal":digest(report)}
        db.execute("INSERT INTO fiscal_issue VALUES(?,?,?)",(identity,specification,packed(signed)))
        return signed


def enquire(store,request):
    identity=name(request["statement"])
    db=store.connect()
    db.execute("BEGIN")
    try:
        recorded=db.execute("SELECT request,report FROM fiscal_issue WHERE name=?",(identity,)).fetchone()
        if recorded is None:raise ValueError("no issued fiscal statement has that number")
        scope=json.loads(recorded["request"])
        original=json.loads(recorded["report"])
        definition=original["calendar"]
        prior_view={"statement":identity,**prepare(db,scope,definition,original["through_filing"])}
        if digest(prior_view)!=original["seal"] or prior_view!={k:v for k,v in original.items() if k!="seal"}:
            raise Conflict("original fiscal statement cannot be reconstructed from its published population")
        cut=accepted_cut(db,request.get("through_filing"))
        if type(cut) is not int or cut<original["through_filing"]:
            raise ValueError("comparison has to follow the original issue")
        new=prepare(db,scope,definition,cut)
        changes={}
        for label,current in new["windows"].items():
            before=original["windows"][label]
            changes[label]={basis:{key:value-before[basis][key] for key,value in current[basis].items()}
                            for basis in ("effective","posted","posted_less_effective")}
        return {"statement":identity,"original":original["seal"],"from_filing":original["through_filing"],
                "through_filing":cut,"entries_since_issue":new["entries_seen"]-original["entries_seen"],
                "latest_population":new["population"],"changes":changes}
    finally:
        db.rollback()


ROUTES={"/v1/fiscal-close":issue,"/v1/fiscal-restatement":enquire}
