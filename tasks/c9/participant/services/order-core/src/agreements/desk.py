from platform_runtime.httpd import Conflict
from .amendments import Instruction,opening_lines
from .edition_store import append,current,digest,prior_instruction,remember,snapshot
from .keys import BookingKey,component,revision,units


def issue(store,r):
    key=BookingKey.read(r)
    operation=component(r["operation"],"instruction")
    mark=units(r["at"])
    authority=component(r["authority"],"authority")
    lines=opening_lines(r["lines"])
    fingerprint=digest(r)
    with store.write() as db:
        existing=prior_instruction(db,key,operation,fingerprint)
        if existing is not None:return existing
        if current(db,key) is not None:raise Conflict("booking already has a signed edition")
        proof=append(db,key,0,lines,authority,mark,None)
        answer={"revision":0,"proof":proof,"gross_minor":sum(x.gross for x in lines.values())}
        remember(db,key,operation,fingerprint,answer)
    return answer


def amend(store,r):
    key=BookingKey.read(r)
    instruction=Instruction.parse(r)
    fingerprint=digest(r)
    at=units(r["at"])
    with store.write() as db:
        known=prior_instruction(db,key,instruction.operation,fingerprint)
        if known is not None:return known
        revision_id=current(db,key)
        if revision_id!=instruction.expected:raise Conflict("signed revision does not match the quoted predecessor")
        lines,authority=snapshot(db,key,revision_id)
        previous=db.execute("SELECT proof,issued_at FROM signed_editions WHERE merchant=? AND booking=? AND revision=?",
                            (key.merchant,key.booking,revision_id)).fetchone()
        if at<previous["issued_at"]:raise ValueError("new edition predates its predecessor")
        updated,amounts=instruction.apply(lines)
        proof=append(db,key,revision_id+1,updated,authority,at,previous["proof"])
        answer={"revision":revision_id+1,"proof":proof,"movement_minor":sum(amounts.values()),"line_movements":amounts}
        remember(db,key,instruction.operation,fingerprint,answer)
    return answer


def inspect(store,r):
    key=BookingKey.read(r)
    db=store.connect()
    n=revision(r["revision"]) if "revision" in r else current(db,key)
    if n is None:raise ValueError("unknown booking")
    lines,authority=snapshot(db,key,n)
    return {"revision":n,"authority":authority,"lines":[line.record() for line in lines.values()]}


ROUTES={"/v1/agreement":issue,"/v1/amend":amend,"/v1/signed-edition":inspect}
