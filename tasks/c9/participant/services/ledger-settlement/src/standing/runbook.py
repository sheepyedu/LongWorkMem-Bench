"""A frozen queue of due warrants, delivered with renewable worker leases."""
from correspondence.advice import digest,integer,label,packed
from platform_runtime.httpd import Conflict
from .civil import moment


from .run_status import find, summary


def open_run(store,r):
    name=label(r["job"],"run id");series=label(r["series"],"series")
    cutoff=r["cutoff"];moment(cutoff)
    with store.write() as db:
        old=db.execute("SELECT series,cutoff FROM sweep_run WHERE job=?",(name,)).fetchone()
        if old:
            if (old["series"],old["cutoff"])!=(series,cutoff):
                raise Conflict("run id is already bound to another cutoff")
            return summary(db,name)
        if not db.execute("SELECT 1 FROM standing_terms WHERE series=?",(series,)).fetchone():
            raise ValueError("unknown standing instruction")
        rows=db.execute("""
            SELECT w.ticket,w.operation,w.fingerprint,w.due,a.units FROM standing_warrant w JOIN allocations a
            ON w.ticket=a.ticket WHERE w.series=? AND w.due<=? AND w.completed=0 AND NOT EXISTS
              (SELECT 1 FROM sweep_task old WHERE old.ticket=w.ticket AND old.state!='abandoned')
            ORDER BY w.due,w.ticket""",(series,cutoff)).fetchall()
        manifest=digest([list(row) for row in rows]);planned=sum(row["units"] for row in rows)
        db.execute("INSERT INTO sweep_run VALUES(?,?,?,?,?,?,0)",(name,series,cutoff,manifest,planned,len(rows)))
        db.executemany("INSERT INTO sweep_task(job,ticket,ordinal,state) VALUES(?,?,?,'pending')",
                       [(name,row["ticket"],i) for i,row in enumerate(rows,1)])
        return summary(db,name)


def lease(store,request):
    name=label(request["job"],"run");owner=label(request["worker"],"worker")
    at=request["at"];moment(at)
    limit=integer(request.get("limit",32),"lease batch",1,256)
    lifetime=integer(request.get("seconds",60),"lease lifetime",1,3600)
    with store.write() as db:
        job=find(db,name)
        if at<job["cutoff"]:raise ValueError("worker clock precedes the run cutoff")
        if job["closed"]:return {"job":name,"leases":[]}
        eligible=db.execute("""
            SELECT t.ticket,t.generation,w.operation,a.units FROM sweep_task t JOIN standing_warrant w
            ON t.ticket=w.ticket JOIN allocations a ON t.ticket=a.ticket WHERE job=? AND
            (state='pending' OR (state='leased' AND deadline<=?))
            ORDER BY ordinal LIMIT ?""",(name,at,limit)).fetchall()
        leased=[]
        for row in eligible:
            token=row["generation"]+1
            db.execute("UPDATE sweep_task SET state='leased',worker=?,deadline=?,generation=? WHERE job=? AND ticket=?",
                       (owner,at+lifetime,token,name,row["ticket"]))
            leased.append({"ticket":row["ticket"],"generation":token,"until":at+lifetime,
                           "operation":row["operation"],"units":row["units"]})
        return {"job":name,"leases":leased}


def identify(db,request):
    name=label(request["job"],"run");ticket=label(request["ticket"],"ticket")
    owner=label(request["worker"],"worker");generation=integer(request["generation"],"generation",1,2**63-1)
    row=db.execute("""
        SELECT t.*,w.operation,w.due FROM sweep_task t JOIN standing_warrant w ON t.ticket=w.ticket
        WHERE t.job=? AND t.ticket=?""",(name,ticket)).fetchone()
    if row is None:raise ValueError("ticket is not on this worklist")
    if row["worker"]!=owner or row["generation"]!=generation:
        raise Conflict("stale standing-order lease")
    return row


def abandon(store,request):
    name=label(request["job"],"run")
    at=request["at"];moment(at)
    with store.write() as db:
        job=find(db,name)
        if job["closed"]:return summary(db,name)
        held=db.execute("SELECT count(*) FROM sweep_task WHERE job=? AND state='leased' AND deadline>?",(name,at)).fetchone()[0]
        if held:raise Conflict("a worker still owns an active lease")
        db.execute("UPDATE sweep_task SET state='abandoned',worker=NULL WHERE job=? AND state IN ('pending','leased')",(name,))
        db.execute("UPDATE sweep_run SET closed=1 WHERE job=?",(name,))
        return summary(db,name)
